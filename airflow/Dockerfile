# Image officielle d'Airflow, version figée
FROM apache/airflow:3.4.0

# Bibliothèques utilisées par le paquet ingest (requests est déjà dans l'image).
# On répète la version d'Airflow pour que pip ne la change pas.
RUN pip install --no-cache-dir "apache-airflow==3.4.0" \
    "oracledb==26.2.0" "python-dotenv==1.2.4" "truststore==0.10.5" "psycopg[binary]==3.3.10"
