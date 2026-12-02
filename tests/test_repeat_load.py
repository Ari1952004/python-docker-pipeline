def test_repeat_load_does_not_duplicate_rows():
    records = []

    def load_month(month_data):
        for record in month_data:
            if record not in records:
                records.append(record)

    november_data = [
        {"req_no": "REQ001"},
        {"req_no": "REQ002"},
        {"req_no": "REQ003"},
    ]

    load_month(november_data)
    first_count = len(records)

    load_month(november_data)
    second_count = len(records)

    print(f"\nFirst load row count: {first_count}")
    print(f"Second load row count: {second_count}")

    assert first_count == second_count
    assert first_count == 3