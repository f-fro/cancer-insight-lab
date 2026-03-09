# Dockerfile
FROM python:3.11-slim

# Установка зависимостей ОС
RUN apt-get update && apt-get install -y curl gcc git

# Установка Ollama
RUN curl -fsSL https://ollama.com/install.sh | sh
ARG OLLAMA_PULL_MODEL=llama3.1:8b
RUN ollama pull ${OLLAMA_PULL_MODEL}

# Настройка пользователя (требование HF Spaces)
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH"

# Рабочая директория
WORKDIR /app

# Копирование зависимостей и установка Python-пакетов
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --upgrade -r requirements.txt

# Копирование всего проекта
COPY --chown=user . .

# Запуск: сначала ollama serve в фоне, потом Streamlit на порту 7860
CMD sh -c "ollama serve & sleep 5 && streamlit run ui.py --server.port=7860 --server.address=0.0.0.0"
