# llm_helper.py - Dùng Ollama local (offline, miễn phí)
import ollama
import re

def generate_sql(question: str, schema_summary: str) -> str:
    prompt = f"""Bạn là chuyên gia SQL phân tích báo cáo tài chính Việt Nam.

Các bảng có sẵn:
- balance_sheet: bảng cân đối kế toán (mã 100, 110, 111, ...)
- income_statement: báo cáo kết quả kinh doanh (mã 01, 10, 20, ...)
- cash_flow: báo cáo lưu chuyển tiền tệ
- financial_reports: thông tin chung

Cột quan trọng: item_code, item_value (đơn vị VND), sign (1 hoặc -1), item_name, level, parent_item_id

Yêu cầu:
- Chỉ trả về DUY NHẤT một câu SELECT hợp lệ cho DuckDB
- Không giải thích, không markdown, không ```sql
- Nếu cần đơn vị tỷ đồng: chia cho 1000000000 và alias là ty_VND
- Nếu không trả lời được: SELECT 'Không thể trả lời từ dữ liệu hiện có' AS message

Schema:
{schema_summary}

Câu hỏi: {question}

SQL: """

    try:
        # Gọi Ollama local
        response = ollama.chat(
            model="deepseek-coder:6.7b",  # thay bằng tên model bạn đã pull, ví dụ: deepseek-coder-v2 nếu pull cái lớn hơn
            messages=[{"role": "user", "content": prompt}],
            options={
                "temperature": 0.0,   # để SQL chính xác
                "num_predict": 300    # giới hạn token sinh ra
            }
        )

        sql = response['message']['content'].strip()

        # Làm sạch output (phòng trường hợp model thêm markdown)
        sql = re.sub(r'^```sql\s*', '', sql, flags=re.IGNORECASE)
        sql = re.sub(r'\s*```$', '', sql)
        sql = sql.strip()

        return sql

    except Exception as e:
        return f"-- Lỗi gọi Ollama: {str(e)}\nHãy kiểm tra Ollama đang chạy chưa (ollama serve hoặc ollama run model)."