import io
from datetime import datetime

import pandas as pd
import streamlit as st

st.set_page_config(page_title="CSV Data Quality Checker", layout="wide")
st.title("CSV Data Quality Checker")
st.write("Upload a CSV file to check missing values, duplicate participant IDs, invalid dates, out-of-range values, category coding issues, and basic descriptive statistics.")

DEFAULT_RULES = {
    "Age": {"min": 18, "max": 100},
    "BMI": {"min": 10, "max": 50},
    "Systolic_BP": {"min": 80, "max": 250},
}
VALID_CATEGORIES = {
    "Gender": ["Male", "Female"],
    "Study_Group": ["Control", "Intervention"],
}

uploaded_file = st.file_uploader("Upload CSV", type=["csv"])

@st.cache_data
def load_sample():
    return pd.read_csv("sample_participants.csv")

if uploaded_file is not None:
    df = pd.read_csv(uploaded_file)
else:
    st.info("No file uploaded. Using the bundled sample_participants.csv.")
    df = load_sample()

st.subheader("Dataset Preview")
st.dataframe(df, use_container_width=True)

st.subheader("Column Settings")
ncols = st.columns(4)
with ncols[0]:
    id_col = st.selectbox("Participant ID column", df.columns, index=list(df.columns).index("Participant_ID") if "Participant_ID" in df.columns else 0)
with ncols[1]:
    date_col = st.selectbox("Date column", df.columns, index=list(df.columns).index("Enrollment_Date") if "Enrollment_Date" in df.columns else 0)
with ncols[2]:
    numeric_cols = st.multiselect("Numeric columns for stats", df.columns, default=[c for c in ["Age", "BMI", "Systolic_BP"] if c in df.columns])
with ncols[3]:
    date_format = st.text_input("Expected date format", value="%Y-%m-%d")

# Convert selected numeric columns safely.
df_checked = df.copy()
for col in numeric_cols:
    df_checked[col] = pd.to_numeric(df_checked[col], errors="coerce")

# Missing values.
missing_summary = df.isna().sum().reset_index()
missing_summary.columns = ["Column", "Missing_Count"]
missing_summary["Missing_Percent"] = (missing_summary["Missing_Count"] / len(df) * 100).round(2)
missing_cells = []
for idx, row in df.iterrows():
    for col in df.columns:
        if pd.isna(row[col]) or str(row[col]).strip() == "":
            missing_cells.append({"Row_Number": idx + 2, id_col: row.get(id_col, None), "Column": col})
missing_cells_df = pd.DataFrame(missing_cells)

# Duplicate participant IDs.
duplicate_ids_df = df[df.duplicated(id_col, keep=False)].sort_values(id_col) if id_col in df.columns else pd.DataFrame()

# Invalid dates.
invalid_dates = []
if date_col in df.columns:
    for idx, value in df[date_col].items():
        try:
            if pd.isna(value) or str(value).strip() == "":
                continue
            datetime.strptime(str(value), date_format)
        except ValueError:
            invalid_dates.append({"Row_Number": idx + 2, id_col: df.loc[idx, id_col], date_col: value, "Issue": "Invalid date"})
invalid_dates_df = pd.DataFrame(invalid_dates)

# Out-of-range values.
out_of_range = []
for col, rule in DEFAULT_RULES.items():
    if col in df_checked.columns:
        values = pd.to_numeric(df_checked[col], errors="coerce")
        mask = (values < rule["min"]) | (values > rule["max"])
        for idx in df_checked[mask].index:
            out_of_range.append({
                "Row_Number": idx + 2,
                id_col: df.loc[idx, id_col],
                "Column": col,
                "Value": df.loc[idx, col],
                "Expected_Range": f'{rule["min"]} to {rule["max"]}',
            })
out_of_range_df = pd.DataFrame(out_of_range)

# Category coding issues.
category_issues = []
for col, valid_values in VALID_CATEGORIES.items():
    if col in df.columns:
        mask = ~df[col].isin(valid_values) & df[col].notna()
        for idx in df[mask].index:
            category_issues.append({
                "Row_Number": idx + 2,
                id_col: df.loc[idx, id_col],
                "Column": col,
                "Value": df.loc[idx, col],
                "Valid_Values": ", ".join(valid_values),
            })
category_issues_df = pd.DataFrame(category_issues)

# Descriptive stats: mean, median, mode.
stats_rows = []
for col in numeric_cols:
    values = pd.to_numeric(df[col], errors="coerce").dropna()
    mode_values = values.mode()
    stats_rows.append({
        "Variable": col,
        "Count": int(values.count()),
        "Missing": int(df[col].isna().sum()),
        "Mean": round(values.mean(), 2) if not values.empty else None,
        "Median": round(values.median(), 2) if not values.empty else None,
        "Mode": ", ".join([str(v) for v in mode_values.tolist()]) if not mode_values.empty and len(mode_values) < len(values) else "No mode",
        "Min": values.min() if not values.empty else None,
        "Max": values.max() if not values.empty else None,
    })
stats_df = pd.DataFrame(stats_rows)

# Simple clean-up suggestions.
cleaned_df = df.copy()
if "Gender" in cleaned_df.columns:
    cleaned_df["Gender"] = cleaned_df["Gender"].replace({"F": "Female", "M": "Male"})
if "Study_Group" in cleaned_df.columns:
    cleaned_df.loc[~cleaned_df["Study_Group"].isin(VALID_CATEGORIES["Study_Group"]), "Study_Group"] = pd.NA
for col, rule in DEFAULT_RULES.items():
    if col in cleaned_df.columns:
        numeric_values = pd.to_numeric(cleaned_df[col], errors="coerce")
        cleaned_df.loc[(numeric_values < rule["min"]) | (numeric_values > rule["max"]), col] = pd.NA
if date_col in cleaned_df.columns:
    parsed_dates = pd.to_datetime(cleaned_df[date_col], format=date_format, errors="coerce")
    cleaned_df[date_col] = parsed_dates.dt.strftime("%Y-%m-%d")

# Display results.
st.subheader("Data Quality Summary")
kpi_cols = st.columns(5)
kpi_cols[0].metric("Rows", len(df))
kpi_cols[1].metric("Columns", len(df.columns))
kpi_cols[2].metric("Duplicate IDs", duplicate_ids_df[id_col].nunique() if not duplicate_ids_df.empty else 0)
kpi_cols[3].metric("Invalid Dates", len(invalid_dates_df))
kpi_cols[4].metric("Out-of-Range Values", len(out_of_range_df))

with st.expander("Missing Values", expanded=True):
    st.dataframe(missing_summary, use_container_width=True)
    if not missing_cells_df.empty:
        st.write("Missing cells")
        st.dataframe(missing_cells_df, use_container_width=True)

with st.expander("Duplicate Participant IDs", expanded=True):
    st.dataframe(duplicate_ids_df, use_container_width=True)

with st.expander("Invalid Dates", expanded=True):
    st.dataframe(invalid_dates_df, use_container_width=True)

with st.expander("Out-of-Range Values", expanded=True):
    st.dataframe(out_of_range_df, use_container_width=True)

with st.expander("Category Coding Issues", expanded=True):
    st.dataframe(category_issues_df, use_container_width=True)

st.subheader("Descriptive Statistics")
st.dataframe(stats_df, use_container_width=True)

st.subheader("Cleaned Data Preview")
st.dataframe(cleaned_df, use_container_width=True)

# Downloads.
def dataframe_to_csv_bytes(dataframe):
    return dataframe.to_csv(index=False).encode("utf-8")

st.download_button("Download cleaned CSV", dataframe_to_csv_bytes(cleaned_df), "cleaned_data.csv", "text/csv")
st.download_button("Download descriptive statistics CSV", dataframe_to_csv_bytes(stats_df), "descriptive_statistics.csv", "text/csv")
st.download_button("Download out-of-range report CSV", dataframe_to_csv_bytes(out_of_range_df), "out_of_range_report.csv", "text/csv")

output = io.BytesIO()
with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
    df.to_excel(writer, index=False, sheet_name="Original_Data")
    cleaned_df.to_excel(writer, index=False, sheet_name="Cleaned_Data")
    missing_summary.to_excel(writer, index=False, sheet_name="Missing_Summary")
    duplicate_ids_df.to_excel(writer, index=False, sheet_name="Duplicate_IDs")
    invalid_dates_df.to_excel(writer, index=False, sheet_name="Invalid_Dates")
    out_of_range_df.to_excel(writer, index=False, sheet_name="Out_of_Range")
    category_issues_df.to_excel(writer, index=False, sheet_name="Category_Issues")
    stats_df.to_excel(writer, index=False, sheet_name="Descriptive_Stats")

st.download_button(
    "Download full Excel report",
    data=output.getvalue(),
    file_name="data_quality_report.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)
