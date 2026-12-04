# EthioDeploy setup

Create a Web Service from this repository with root directory blank and Start Command `uvicorn app:app --host 0.0.0.0 --port $PORT`. Add the MySQL addon from the project's Addons tab. The addon injects DATABASE_URL automatically; do not publish it or enter your laptop's credentials.

Import the existing MySQL database through the EthioDeploy project's Database > Backups > Import a SQL file. Export a dump of your local `reversal_desk` database including data, schema and triggers from MySQL Workbench (Server > Data Export, select `reversal_desk`, select Export to Self-Contained File, and Start Export). In the host's import page use Start from an empty database when offered. The older root `Reversal-Desk-Database.sql` is not the current live database. Export the actual local database.

When import finishes, open `/api/health` on the deployed URL and confirm `status: ready`, then check Orders and Reviews. The Free plan has limited memory and database capacity; a full historical import or model operation may exceed it. Never commit `.env` or the database export to GitHub.
