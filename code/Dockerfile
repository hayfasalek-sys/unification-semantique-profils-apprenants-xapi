# Image unique de la chaîne : scripts, contrôles HermiT (Java), embeddings, tableau de bord
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    MEMOIRE_BASE=/data

# Java pour HermiT (owlready2), gcc pour le module optimisé d'owlready2
RUN apt-get update \
 && apt-get install -y --no-install-recommends default-jre-headless gcc \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /code
COPY requirements.txt .
# PyTorch en version processeur seulement (bien plus léger que la version GPU)
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

# Modèle d'embeddings téléchargé une fois pour toutes : l'image fonctionne ensuite hors ligne
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')"
ENV HF_HUB_OFFLINE=1

COPY . .
RUN chmod +x tout_lancer.sh

CMD ["bash"]
