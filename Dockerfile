# Usa uma imagem leve do Python 3.9
FROM python:3.9-slim

# ==============================================================================
# 1. INSTALAÇÃO DO UV (Gerenciador de Pacotes)
# ==============================================================================
# Copia o executável do uv diretamente da imagem oficial
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# ==============================================================================
# 2. CONFIGURAÇÃO DE FUSO HORÁRIO (Essencial para o agendamento 11h/18h)
# ==============================================================================
ENV TZ=America/Belem

# Instala o pacote de zona de tempo e configura o relógio do sistema
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && \
    ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# ==============================================================================
# 3. INSTALAÇÃO DAS DEPENDÊNCIAS
# ==============================================================================
WORKDIR /app

# Configurações do UV para ambiente Docker
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

# Copia APENAS os arquivos de dependência primeiro (para usar cache do Docker)
COPY pyproject.toml uv.lock ./

# Instala as dependências travadas no arquivo de lock
# --frozen: Garante que instalará exatamente as versões do uv.lock
# --no-dev: Não instala ferramentas de desenvolvimento
RUN uv sync --frozen --no-dev

# Adiciona o ambiente virtual criado pelo uv ao PATH do sistema
# Isso permite rodar 'python' direto, sem precisar digitar '.venv/bin/python'
ENV PATH="/app/.venv/bin:$PATH"

# ==============================================================================
# 4. APLICAÇÃO
# ==============================================================================
# Copia o código fonte principal
COPY main.py .

# Cria as pastas para persistência de dados (Logs e Downloads)
RUN mkdir -p /app/downloads /app/logs

# Expõe a porta do servidor Web
EXPOSE 8080

# Comando para iniciar o robô
CMD ["python", "main.py"]