# main.py
from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import uuid
from pathlib import Path
from database import db_manager, UPLOAD_DIR
from llm_helper import generate_sql

app = FastAPI(title="Chat Phân Tích Báo Cáo Tài Chính (JSON)")

app.mount("/static", StaticFiles(directory="static"), name="static")

class ChatRequest(BaseModel):
    session_id: str
    message: str

@app.get("/", response_class=HTMLResponse)
async def get_frontend():
    with open("static/index.html", encoding="utf-8") as f:
        return f.read()

@app.get("/start")
async def start_session():
    session_id = str(uuid.uuid4())
    return {"session_id": session_id}

@app.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    session_id: str = Form(...)
):
    if not file.filename.lower().endswith(".json"):
        raise HTTPException(400, detail="Chỉ chấp nhận file .json")

    file_path = UPLOAD_DIR / f"{session_id}_{file.filename}"
    with file_path.open("wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)

    con = db_manager.get_or_create(session_id, file_path)
    schema = db_manager.get_schema_summary(con)
    print("[DEBUG SCHEMA SAU UPLOAD]:", schema)

    return {"status": "success", "message": f"File {file.filename} đã upload thành công. Bạn có thể hỏi về số liệu ngay bây giờ!"}

@app.post("/chat")
async def chat_with_data(req: ChatRequest):
    if not req.session_id:
        raise HTTPException(400, "Thiếu session_id")

    con = db_manager.get_or_create(req.session_id)
    schema = db_manager.get_schema_summary(con)

    msg_lower = req.message.lower().strip()

    # Đặc biệt: hỏi về danh sách bảng / schema
    if any(kw in msg_lower for kw in [
        "bảng nào", "table nào", "danh sách bảng", "show tables", 
        "các bảng", "hiện có những bảng", "schema", "bảng hiện có", 
        "danh sách table", "có những bảng", "các table"
    ]):
        if not schema.strip() or "chưa có dữ liệu" in schema.lower():
            answer = "<p style='color: black;'>Hiện chưa có bảng dữ liệu nào. Hãy upload file JSON báo cáo tài chính trước nhé!</p>"
        else:
            answer = "<h3 style='color: black;'>Danh sách bảng hiện có trong dữ liệu:</h3>" + schema.replace("\n", "<br>- ")
            answer += "<br><br><p style='color: black;'>Bạn có thể hỏi chi tiết về bất kỳ bảng nào (ví dụ: Tổng tài sản, Lợi nhuận sau thuế, Doanh thu thuần...)</p>"
        return {"user_message": req.message, "answer": answer, "sql_used": "N/A (hiển thị schema trực tiếp)"}

    # Gọi LLM để sinh SQL
    sql = generate_sql(req.message, schema)

    try:
        result_df = con.execute(sql).fetchdf()
        if result_df.empty:
            answer = "<p style='color: black;'>Không tìm thấy dữ liệu phù hợp với câu hỏi.</p>"
        else:
            # Kiểm tra nếu query từ bảng financial_reports (thông tin chung, thường 1 dòng)
            if 'financial_reports' in sql.lower() or (len(result_df) == 1 and 'symbol' in result_df.columns):
                row = result_df.iloc[0]
                company = row.get('company_name', row.get('symbol', 'Không rõ'))
                report_name = row.get('report_name', 'Báo cáo tài chính')
                report_year = row.get('report_year', 'Không rõ')
                report_quarter = row.get('report_quarter', 'N/A')
                is_audited = 'Đã kiểm toán' if row.get('is_audited') == 1 else 'Chưa kiểm toán'
                is_reviewed = 'Đã soát xét' if row.get('is_reviewed') == 1 else 'Chưa soát xét'
                report_url = row.get('report_url', 'Không có link')

                answer = f"""
                <h3 style='color: black;'>Thông tin báo cáo tài chính:</h3>
                <ul style='color: black;'>
                    <li><strong>Công ty:</strong> {company}</li>
                    <li><strong>Tên báo cáo:</strong> {report_name}</li>
                    <li><strong>Năm báo cáo:</strong> {report_year}</li>
                    <li><strong>Quý:</strong> {report_quarter}</li>
                    <li><strong>Trạng thái kiểm toán:</strong> {is_audited}</li>
                    <li><strong>Trạng thái soát xét:</strong> {is_reviewed}</li>
                    <li><strong>Link báo cáo (nếu có):</strong> {report_url}</li>
                </ul>
                """
            else:
                # Format số dễ đọc
                for col in result_df.columns:
                    if result_df[col].dtype in ['int64', 'float64']:
                        def format_number(x):
                            if x is None or x != x:
                                return "0"
                            if abs(x) > 1_000_000_000_000:
                                return f"{x / 1_000_000_000:,.2f} tỷ đồng"
                            return f"{x:,.0f}"
                        result_df[col] = result_df[col].apply(format_number)

                # Tạo bảng HTML đẹp, căn đều, chữ đen
                html_table = '''
                <table style="border-collapse: collapse; width: 100%; margin: 10px 0; font-family: Arial, sans-serif; color: black;">
                    <thead>
                        <tr style="background-color: #e6e6e6; text-align: center; font-weight: bold;">
                '''
                for col in result_df.columns:
                    html_table += f'<th style="border: 1px solid #ccc; padding: 10px;">{col}</th>'
                html_table += '''
                        </tr>
                    </thead>
                    <tbody>
                '''

                for _, row in result_df.iterrows():
                    html_table += '<tr>'
                    for val in row:
                        align = 'right' if isinstance(val, str) and ('tỷ đồng' in val or val.replace(',', '').replace('.', '').isdigit()) else 'left'
                        html_table += f'<td style="border: 1px solid #ddd; padding: 10px; text-align: {align};">{val}</td>'
                    html_table += '</tr>'

                html_table += '</tbody></table>'

                # Tiêu đề
                title = f"<h3 style='color: black;'>Kết quả cho '{req.message}':</h3>"
                if "tổng tài sản" in msg_lower:
                    title = "<h3 style='color: black;'>Tổng tài sản (item_code = '100'):</h3>"
                elif "cân đối" in msg_lower or "xem bảng" in msg_lower:
                    title = "<h3 style='color: black;'>Bảng cân đối tài chính (một phần dữ liệu):</h3>"

                answer = title + html_table

    except Exception as e:
        answer = f"<p style='color: black;'><strong>Lỗi khi thực thi SQL:</strong> {str(e)}</p><br><p style='color: black;'><strong>SQL được sinh ra:</strong></p><pre style='background: #f8f8f8; padding: 10px; border: 1px solid #ddd; color: black;'>{sql}</pre>"

    return {
        "user_message": req.message,
        "answer": answer,
        "sql_used": sql
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)