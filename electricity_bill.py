# electricity_bill.py

def calc_bill(kwh):
    if kwh <= 100:
        return kwh * 60
    elif kwh <= 200:
        return 100 * 60 + (kwh - 100) * 125
    else:
        return 100 * 60 + 100 * 125 + (kwh - 200) * 200

try:
    usage = float(input("사용량(kWh): "))
    print(f"전기요금: {calc_bill(usage):,.0f}원")
except:
    print("숫자를 입력해주세요!")
