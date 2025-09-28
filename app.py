# app.py
import streamlit as st
import pandas as pd
import sqlite3
import re
from io import BytesIO
import plotly.express as px

st.set_page_config(page_title="AI Data Agent - Demo", layout="wide")
st.title("AI Data Agent — Excel → Q&A + Charts (Streamlit demo)")

uploaded = st.file_uploader("Upload an Excel file (.xlsx, .xls, .csv)", type=['xlsx','xls','csv'])
if not uploaded:
    st.info("Upload an Excel or CSV file to begin.")
    st.stop()

# Read Excel/CSV
def read_sheets(file) -> dict:
    if getattr(file, "type", "") == "text/csv" or str(file).lower().endswith('.csv'):
        df = pd.read_csv(file)
        return {"Sheet1": df}
    else:
        return pd.read_excel(file, sheet_name=None)

# Clean dataframe
def sanitize_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    newcols = []
    for i, c in enumerate(df.columns):
        if str(c).strip() == "" or "unnamed" in str(c).lower():
            newcols.append(f"col_{i}")
        else:
            newcols.append(str(c).strip())
    df.columns = newcols
    df.dropna(axis=1, how='all', inplace=True)
    df.dropna(axis=0, how='all', inplace=True)
    df = df.reset_index(drop=True)
    return df

sheets = read_sheets(uploaded)
sheet_names = list(sheets.keys())
choice = st.selectbox("Choose sheet to analyze", sheet_names)
df = sanitize_df(sheets[choice])

st.subheader("Preview (cleaned data)")
st.dataframe(df.head(200))

# Save to SQLite
conn = sqlite3.connect("data.db", check_same_thread=False)
df.to_sql("uploaded_table", conn, if_exists="replace", index=False)
st.success("Data saved into SQLite as `uploaded_table`.")

# Natural language Q&A
st.markdown("### Ask a question about the data")
st.caption("Examples: `total sales by region`, `average price by category`, `count orders per customer`")
question = st.text_input("Your question (natural language)", "")

def answer_with_heuristics(q, df):
    ql = q.lower().strip()
    if ql == "":
        return "Type a question like 'total sales by region'", None

    agg = None
    if "total" in ql or "sum" in ql:
        agg = "sum"
    elif "average" in ql or "mean" in ql or "avg" in ql:
        agg = "mean"
    elif "count" in ql or "how many" in ql:
        agg = "count"

    metric_candidates = ["amount", "sales", "price", "revenue", "total", "value"]
    metric = None
    for col in df.columns:
        for key in metric_candidates:
            if key in col.lower():
                metric = col
                break
        if metric:
            break

    group_col = None
    m = re.search(r"by\s+([a-zA-Z0-9_ ]+)", ql)
    if m:
        candidate = m.group(1).strip()
        for col in df.columns:
            if candidate in col.lower():
                group_col = col
                break
        if not group_col:
            for word in candidate.split():
                for col in df.columns:
                    if word in col.lower():
                        group_col = col
                        break
                if group_col:
                    break

    if not group_col:
        nonnum = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
        if nonnum:
            group_col = nonnum[0]

    try:
        if agg == "count":
            res = df.groupby(group_col).size().reset_index(name="count")
            fig = px.bar(res, x=group_col, y="count", title=f"Count by {group_col}")
            return res, fig
        if metric:
            if agg == "sum":
                res = df.groupby(group_col)[metric].sum().reset_index()
                fig = px.bar(res, x=group_col, y=metric, title=f"Sum of {metric} by {group_col}")
                return res, fig
            elif agg == "mean":
                res = df.groupby(group_col)[metric].mean().reset_index()
                fig = px.bar(res, x=group_col, y=metric, title=f"Average {metric} by {group_col}")
                return res, fig
        return df.describe(include='all').T, None
    except Exception as e:
        return f"Failed: {e}", None

if st.button("Answer"):
    out, fig = answer_with_heuristics(question, df)
    if isinstance(out, str):
        st.write(out)
    else:
        st.dataframe(out.head(200))
    if fig is not None:
        st.plotly_chart(fig, use_container_width=True)

