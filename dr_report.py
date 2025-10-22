# dr_report.py

import csv
from datetime import datetime

data = [
    ["고객명", "감축량(kWh)", "정산단가(원/kWh)", "정산금(원)"],
    ["A냉동창고", 120, 50, 120 * 50],
    ["B물류센터", 200, 50, 200 * 50],
    ["C공장", 95, 50, 95 * 50],
]

filename = f"DR_Report_{datetime.now().strftime('%Y%m%d')}.csv"

with open(filename, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerows(data)

print(f"{filename} 파일이 생성되었습니다.")
