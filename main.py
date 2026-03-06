import os
import requests
import pandas as pd
import schedule
import time
import logging
from datetime import datetime
from threading import Thread
from flask import Flask, jsonify

# ==================================================================
# CONFIGURAÇÃO DE LOGS
# ==================================================================
log_file_path = "/app/logs/app.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.FileHandler(log_file_path),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger()

# ==================================================================
# CONFIGURAÇÕES FIXAS
# ==================================================================
nomes_destinatarios = [
    "INOCENCIO DE SOUSA GORAYEB", "MARIA DE FATIMA LEITE GORAYEB",
    "MARCIA VANIA RIBEIRO DOS SANTOS", "PEDRO AUGUSTO CORREA DOS SANTOS",
    "HELIOS DE FREITAS CORREA", "MARIA DA GLORIA PIRES DA ROCHA",
    "NERIS CINTIA NEVES CORREA", "GABRIEL DE JESUS SANTOS DE OLIVEIRA",
    "ELANE RAQUEL LAGO MONTEIRO"
]

nome_advogada = 'Patricia Gomes da Silva'
numero_oab = '26060'
telegram_token = "8207265345:AAFU6DnsyPf6_UC-8Yt_aPeCA3i-TGSzSik"
telegram_chat_ids = ["1247784990", "6364472397"]
pje_api_token = "" 

downloads_path = "/app/downloads"

# ==================================================================
# APP FLASK
# ==================================================================
app = Flask(__name__)

# ==================================================================
# FUNÇÕES DO ROBÔ
# ==================================================================
def pesquisar_api(url, params, headers):
    try:
        logger.info(f"Consultando API: {url}")
        response = requests.get(url, params=params, headers=headers, timeout=30)
        response.raise_for_status()
        logger.info(f"Resposta API: Status {response.status_code}")
        return response.json()
    except Exception as e:
        logger.error(f"Erro na requisição API: {str(e)}")
    return None

def estruturar_dados(dados):
    lista_dados = []
    if not dados or 'items' not in dados:
        return pd.DataFrame(lista_dados)
    
    logger.info(f"Processando {len(dados['items'])} comunicações da API")
    
    for item in dados['items']:
        nome_advogado_item = item.get('nomeAdvogado', '')
        nome_advogada_presente = nome_advogada.lower() in nome_advogado_item.lower()
        destinatarios = item.get('destinatarios', [])
        
        for destinatario in destinatarios:
            nome_destinatario = destinatario.get('nome', '')
            if nome_destinatario in nomes_destinatarios or nome_advogada_presente:
                logger.info(f"Comunicação relevante encontrada para: {nome_destinatario}")
                item_data = {
                    'hash': item.get('hash', 'N/A'),
                    'data_disponibilizacao': item.get('data_disponibilizacao', 'N/A'),
                    'numero_processo': item.get('numero_processo', 'N/A'),
                    'nomeOrgao': item.get('nomeOrgao', 'N/A'),
                    'texto': item.get('texto', 'N/A'),
                    'link': item.get('link', 'N/A'),
                    'Nome Destinatário': nome_destinatario,
                    'Nome Advogada': nome_advogada,
                    'Caminho Certidão PDF': ''
                }
                lista_dados.append(item_data)
    
    return pd.DataFrame(lista_dados)

def obter_certidao_pdf(hash_comunicacao, token):
    url = f"https://comunicaapi.pje.jus.br/api/v1/comunicacao/{hash_comunicacao}/certidao"
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    pdf_path = os.path.join(downloads_path, f"certidao_{hash_comunicacao}.pdf")
    
    try:
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 200 and 'application/pdf' in response.headers.get('Content-Type', ''):
            with open(pdf_path, 'wb') as f:
                f.write(response.content)
            return pdf_path
    except Exception as e:
        logger.error(f"Erro ao baixar certidão: {str(e)}")
    return None

def enviar_telegram(token, chat_ids, planilha_path, pdf_paths):
    base_url = f"https://api.telegram.org/bot{token}/sendDocument"
    resultados = []
    
    for chat_id in chat_ids:
        chat_res = []
        try:
            with open(planilha_path, 'rb') as file:
                requests.post(base_url, files={'document': file}, data={'chat_id': chat_id})
            chat_res.append("Planilha: OK")
        except:
            chat_res.append("Planilha: Erro")
        
        for pdf in pdf_paths:
            if os.path.exists(pdf):
                try:
                    with open(pdf, 'rb') as file:
                        requests.post(base_url, files={'document': file}, data={'chat_id': chat_id})
                    chat_res.append(f"PDF {os.path.basename(pdf)}: OK")
                except:
                    chat_res.append(f"PDF {os.path.basename(pdf)}: Erro")
        
        resultados.append(f"Chat {chat_id}: {', '.join(chat_res)}")
    return resultados

def enviar_mensagem(texto):
    url = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
    for chat_id in telegram_chat_ids:
        try:
            requests.post(url, json={'chat_id': chat_id, 'text': texto}, timeout=10)
        except Exception as e:
            logger.error(f"Erro ao enviar msg: {e}")

# ==================================================================
# ROTINA PRINCIPAL
# ==================================================================
def executar_consulta():
    logger.info("INICIANDO CONSULTA AGENDADA")
    logger.info("="*60)
    
    data_hoje = datetime.now().strftime('%Y-%m-%d')
    logger.info(f"Data da consulta (System Time): {data_hoje}")
    
    url = 'https://comunicaapi.pje.jus.br/api/v1/comunicacao'
    params = {
        'numeroOab': numero_oab, 'ufOab': 'pa', 'nomeAdvogado': nome_advogada,
        'dataDisponibilizacaoInicio': data_hoje, 'dataDisponibilizacaoFim': data_hoje,
        'itensPorPagina': 100, 'meio': 'D'
    }
    
    dados = pesquisar_api(url, params, {'accept': 'application/json'})
    if not dados:
        msg = f"⚠️ Erro ao consultar API PJe ({data_hoje})"
        logger.error(msg)
        enviar_mensagem(msg)
        return

    df = estruturar_dados(dados)
    
    # ---------------------------------------------------------
    # AVISO DE "NENHUM RESULTADO" (ATIVADO E CORRIGIDO)
    # ---------------------------------------------------------
    if df.empty:
        # Note os 4 espaços antes de 'msg'
        msg = f"🔍 Consulta realizada: Nenhum resultado encontrado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        logger.info(f"Total de comunicações relevantes: 0")
        logger.info(msg)
        enviar_mensagem(msg)
        return
    # ---------------------------------------------------------

    logger.info(f"Total de comunicações relevantes: {len(df)}")
    
    caminhos_certidoes = []
    for i, row in df.iterrows():
        path = obter_certidao_pdf(row['hash'], pje_api_token)
        if path:
            caminhos_certidoes.append(path)
            df.at[i, 'Caminho Certidão PDF'] = path

    planilha_path = os.path.join(downloads_path, f"comunicacoes_{data_hoje}.xlsx")
    df.to_excel(planilha_path, index=False)
    
    res = enviar_telegram(telegram_token, telegram_chat_ids, planilha_path, caminhos_certidoes)
    
    relatorio = f"✅ Relatório {data_hoje}:\n" + "\n".join(res)
    logger.info(relatorio)
    enviar_mensagem(relatorio)

# ==================================================================
# SERVER E AGENDAMENTO
# ==================================================================
@app.route('/')
def home():
    return f"Bot Ativo. Próxima execução: {schedule.next_run()}"

@app.route('/logs')
def logs():
    try:
        with open(log_file_path, 'r') as f: return jsonify(f.readlines()[-50:])
    except: return "Sem logs ainda."

@app.route('/force-run')
def force():
    Thread(target=executar_consulta).start()
    return "Execução manual iniciada."

def agendador():
    schedule.every().day.at("11:00").do(executar_consulta)
    schedule.every().day.at("18:00").do(executar_consulta)
    while True:
        schedule.run_pending()
        time.sleep(60)

if __name__ == "__main__":
    if not os.path.exists(downloads_path): os.makedirs(downloads_path)
    # Garante pasta de logs
    log_dir = os.path.dirname(log_file_path)
    if not os.path.exists(log_dir): os.makedirs(log_dir)

    Thread(target=agendador, daemon=True).start()
    app.run(host="0.0.0.0", port=8080)