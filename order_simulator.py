# order_simulator.py

menu = {"불고기덮밥": 8000, "김치찌개": 7000, "비빔밥": 7500}
total = 0

while True:
    print("\n메뉴:", list(menu.keys()))
    choice = input("주문할 메뉴 (그만하려면 q): ")

    if choice == "q":
        break
    elif choice in menu:
        total += menu[choice]
        print(f"{choice} 추가! 현재 총액: {total}원")
    else:
        print("없는 메뉴입니다.")

print(f"\n최종 결제금액: {total}원")
