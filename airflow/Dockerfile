# Image officielle d'Airflow, version figée
FROM apache/airflow:3.4.0

# On ajoute la bibliothèque Oracle (requests est déjà dans l'image).
# On répète la version d'Airflow pour que pip ne la change pas.
RUN pip install --no-cache-dir "apache-airflow==3.4.0" "oracledb==26.2.0"
