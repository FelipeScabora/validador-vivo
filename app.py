import streamlit as st
import pandas as pd
import requests
import time
import urllib3
from io import BytesIO
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --- 1. CONFIGURAÇÃO DE SEGURANÇA E PÁGINA ---
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
st.set_page_config(page_title="Validador Vivo", layout="wide", page_icon="🟣")

# --- 2. CSS VISUAL (LAYOUT LIMPO E UNIFICADO) ---
st.markdown("""
    <style>
    /* RESET GLOBAL: Força texto escuro e fundo claro */
    html, body, .stApp, p, label, div, span, h1, h2, h3, h4, h5, h6 {
        font-family: 'Segoe UI', sans-serif;
        color: #333333 !important;
    }

    /* Fundo da Aplicação */
    .stApp {
        background-color: #f4f5f7;
    }
    
    /* Estilo do Container Central (Folha Única) */
    [data-testid="stVerticalBlock"] > [style*="flex-direction: column;"] > [data-testid="stVerticalBlock"] {
        background-color: #ffffff;
        padding: 3rem;
        border-radius: 15px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.05);
        border: 1px solid #e0e0e0;
    }

    /* Títulos Roxos */
    h1, h2, h3 {
        color: #660099 !important;
        font-weight: 800 !important;
        text-align: center;
    }
    
    /* Subtítulos */
    .subtitulo {
        text-align: center; 
        color: #666 !important; 
        margin-bottom: 25px;
        font-size: 1.1rem;
    }

    /* --- CORREÇÃO DE INPUTS E MENUS --- */
    .stSelectbox div[data-baseweb="select"] > div {
        background-color: #ffffff !important;
        border-color: #660099 !important;
        color: #333 !important;
    }
    .stSelectbox svg {
        fill: #660099 !important;
    }
    
    /* --- BOTÕES (Roxo Vivo + Texto Branco) --- */
    .stButton > button, div[data-testid="stDownloadButton"] > button {
        background-color: #660099 !important;
        color: white !important;
        border: none !important;
        border-radius: 8px;
        padding: 0.8rem;
        font-weight: bold;
        width: 100%;
        transition: 0.3s;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    .stButton > button:hover, div[data-testid="stDownloadButton"] > button:hover {
        background-color: #50007a !important;
        transform: translateY(-2px);
    }
    /* Força texto branco dentro do botão */
    .stButton > button p, div[data-testid="stDownloadButton"] > button p {
        color: white !important;
    }

    /* --- UPLOAD --- */
    [data-testid="stFileUploader"] section {
        background-color: #fafafa !important;
        border: 1px dashed #660099 !important;
        border-radius: 10px;
    }
    [data-testid="stFileUploader"] button {
        background-color: #660099 !important;
        color: white !important;
        border: none;
    }
    
    /* --- CARDS DE KPI (MÉTRICAS) --- */
    div[data-testid="metric-container"] {
        background-color: #f8f9fa;
        border: 1px solid #e0e0e0;
        padding: 15px;
        border-radius: 10px;
        text-align: center;
        box-shadow: 0 2px 5px rgba(0,0,0,0.05);
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.9rem !important;
        color: #666 !important;
        font-weight: 600;
        justify-content: center;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.8rem !important;
        color: #660099 !important;
        font-weight: 700;
    }

    /* Esconder menus padrão */
    #MainMenu, footer, header {visibility: hidden;}
    </style>
    """, unsafe_allow_html=True)

# --- 3. LÓGICA DE CONEXÃO E DADOS ---

def limpar_cnpj(valor):
    if pd.isna(valor): return ""
    valor = str(valor)
    if valor.endswith('.0'): valor = valor[:-2]
    return ''.join(filter(str.isdigit, valor)).zfill(14)

def get_session():
    """Sessão resiliente para evitar falhas"""
    session = requests.Session()
    retry = Retry(connect=3, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    })
    return session

def consultar_dados_multiplo(lista_cnpjs):
    resultados = []
    total = len(lista_cnpjs)
    bar = st.progress(0)
    status_text = st.empty()
    session = get_session()

    for i, cnpj in enumerate(lista_cnpjs):
        cnpj_limpo = limpar_cnpj(cnpj)
        
        # Estrutura Padrão
        dados = {
            'CNPJ_Ref': cnpj,
            'Razão Social': '',
            'Situação': 'Erro Consulta',
            'Simples Nacional': '-',
            'MEI': '-',
            'Natureza Jurídica': ''
        }

        if len(cnpj_limpo) != 14:
            dados['Situação'] = 'CNPJ Inválido'
            resultados.append(dados)
        else:
            sucesso = False
            
            # --- 1. BRASIL API ---
            if not sucesso:
                try:
                    r = session.get(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj_limpo}", timeout=6, verify=False)
                    if r.status_code == 200:
                        d = r.json()
                        dados['Razão Social'] = d.get('razao_social', '').title()
                        dados['Situação'] = d.get('descricao_situacao_cadastral', 'Ativa').upper()
                        dados['Natureza Jurídica'] = d.get('natureza_juridica', '')
                        dados['Simples Nacional'] = 'SIM' if d.get('opcao_pelo_simples') is True else 'NÃO'
                        dados['MEI'] = 'SIM' if d.get('opcao_pelo_mei') is True else 'NÃO'
                        sucesso = True
                except: pass

            # --- 2. RECEITA WS (BACKUP) ---
            if not sucesso:
                try:
                    if i > 0 and i % 3 == 0: time.sleep(15)
                    r = session.get(f"https://www.receitaws.com.br/v1/cnpj/{cnpj_limpo}", timeout=10, verify=False)
                    if r.status_code == 200:
                        d = r.json()
                        if d.get('status') != 'ERROR':
                            dados['Razão Social'] = d.get('nome', '').title()
                            dados['Situação'] = d.get('situacao', '').upper()
                            dados['Natureza Jurídica'] = d.get('natureza_juridica', '')
                            dados['Simples Nacional'] = 'Verificar' 
                            dados['MEI'] = 'SIM' if 'MEI' in d.get('nome', '').upper() else 'NÃO'
                            sucesso = True
                except: pass
            
            if not sucesso:
                dados['Situação'] = 'Falha API'

            resultados.append(dados)

        bar.progress((i + 1) / total)
        status_text.markdown(f"<p style='text-align:center; color:#555;'><b>Processando: {i+1} de {total}</b></p>", unsafe_allow_html=True)
        time.sleep(0.3) 

    return resultados

# --- 4. LAYOUT PRINCIPAL ---

col_l, col_c, col_r = st.columns([1, 2, 1])

with col_c:
    st.markdown("<h1>🟣</h1>", unsafe_allow_html=True)
    st.title("Validador Cadastral de Clientes")
    st.markdown("<p class='subtitulo'>Sistema de Enriquecimento e tratamento de Dados</p>", unsafe_allow_html=True)
    
    uploaded_file = st.file_uploader("Arraste sua planilha Excel aqui (.xlsx)", type="xlsx")

    if uploaded_file:
        try:
            # GESTÃO DE ESTADO
            arquivo_id = f"{uploaded_file.name}_{uploaded_file.size}"
            
            if "ultimo_arquivo" not in st.session_state or st.session_state["ultimo_arquivo"] != arquivo_id:
                st.session_state["ultimo_arquivo"] = arquivo_id
                st.session_state["df_resultado"] = None

            df_original = pd.read_excel(uploaded_file)
            cols = df_original.columns.tolist()
            
            idx = 0
            for i, col in enumerate(cols):
                if str(col).lower() in ['cnpj', 'cpf/cnpj', 'documento', 'cpf_cnpj']:
                    idx = i
                    break
            
            st.success(f"📂 Arquivo carregado: {len(df_original)} registros totais.")
            
            cnpj_col = st.selectbox("Confirme a coluna de CNPJ:", cols, index=idx)
            st.write("")
            
            # Botão Iniciar
            bt_cols = st.columns([1, 2, 1])
            with bt_cols[1]:
                if st.session_state.get("df_resultado") is None:
                    iniciar = st.button("INICIAR VALIDAÇÃO AGORA", use_container_width=True)
                else:
                    iniciar = False
            
            if iniciar:
                lista_cnpjs_unicos = df_original[cnpj_col].unique().tolist()
                
                if len(lista_cnpjs_unicos) < len(df_original):
                    st.info(f"💡 Otimização: Identificados {len(lista_cnpjs_unicos)} CNPJs únicos em {len(df_original)} linhas. Processando apenas os únicos para maior velocidade.")
                
                dados_api = consultar_dados_multiplo(lista_cnpjs_unicos)
                df_api = pd.DataFrame(dados_api)
                
                # Merge e Salva na Memória
                df_final = pd.merge(df_original, df_api, left_on=cnpj_col, right_on='CNPJ_Ref', how='left')
                if 'CNPJ_Ref' in df_final.columns: df_final = df_final.drop(columns=['CNPJ_Ref'])
                
                st.session_state["df_resultado"] = df_final
                st.rerun()

            # EXIBIÇÃO RELATÓRIO
            if st.session_state.get("df_resultado") is not None:
                df_final = st.session_state["df_resultado"]
                
                st.markdown("---")
                st.markdown("### 📊 Relatório Final")
                st.write("") 
                
                # --- CORREÇÃO DE KPIs ---
                # Total de empresas ÚNICAS (Baseado na coluna de CNPJ)
                total_empresas_unicas = len(df_final[cnpj_col].unique())
                total_linhas_processadas = len(df_final)
                
                qtd_mei = len(df_final[df_final['MEI'].str.contains('SIM', na=False, case=False)])
                qtd_simples = len(df_final[df_final['Simples Nacional'].str.contains('SIM', na=False, case=False)])
                qtd_falhas = len(df_final[df_final['Situação'].str.contains('ERRO|FALHA|INVÁLIDO', na=False, case=False)])
                qtd_baixadas = len(df_final[df_final['Situação'].str.contains('BAIXADA|INAPTA|NULA', na=False, case=False)])
                
                k_row1 = st.columns(3)
                k_row2 = st.columns(3)
                
                # Linha 1
                k_row1[0].metric("Total de empresas (Únicas)", total_empresas_unicas)
                k_row1[1].metric("Linhas Processadas", total_linhas_processadas)
                k_row1[2].metric("É MEI?", qtd_mei)
                
                # Linha 2
                k_row2[0].metric("Optante Simples", qtd_simples)
                k_row2[1].metric("Empresas Baixadas", qtd_baixadas)
                k_row2[2].metric("Falhas/Inválidos", qtd_falhas, delta_color="inverse")
                
                st.markdown("---")
                
                # --- BOTÕES DE AÇÃO (CENTRALIZADOS E EMPILHADOS) ---
                d_cols = st.columns([1, 2, 1])
                with d_cols[1]:
                    # 1. Botão Download
                    output = BytesIO()
                    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                        df_final.to_excel(writer, index=False)
                    
                    st.download_button(
                        label="📥 BAIXAR PLANILHA FINALIZADA",
                        data=output.getvalue(),
                        file_name="Base_Vivo_Validada.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True
                    )
                    
                    st.write("") # Espaço vazio entre os botões
                    
                    # 2. Botão Limpar (Logo abaixo)
                    if st.button("Limpar e Iniciar Nova Validação", use_container_width=True):
                        st.session_state["df_resultado"] = None
                        st.rerun()

        except Exception as e:
            st.error(f"Erro: {e}")

st.markdown("<br><br><p style='text-align: center; font-size: 0.8rem; color: #999;'>Dominio Telecom | Criado por Felipe Scabora</p>", unsafe_allow_html=True)