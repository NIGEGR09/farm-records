# Farm Records app

Streamlit app for vegetable farms in Jordan (English / Arabic), stored in Supabase.

- **Today, Market prices, Weather and water, Crop planner:** public data (WFP, FAOSTAT, World Bank, NASA POWER) and live 7-day weather from Open-Meteo.
- **Warehouse:** items, prices, stock in and out, what is left and its value, low-stock warnings, material cost per crop.
- **My profit, Add record, Records:** the farm's sales, expenses and harvests.
- **Data and Excel:** see and download a selection of the public data (recent years) and all farm records as Excel or CSV, and import records from an Excel template.

Files: `farm_app.py` (start and menu), `app_core.py` (shared parts), `views/` (one file per page), `farm_app_tables.py` (the farm's tables), `farm_app_text.py` (words).

The database link is never in this code. It goes in Streamlit Secrets as `db_url`; `edit_password` makes the app view-only for visitors.
