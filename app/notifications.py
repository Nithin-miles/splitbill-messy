import os


def format_summary(group_name, transfers):
    currency = os.getenv("CURRENCY", "Rs")
    if not transfers:
        return group_name + " is settled"
    bits = [group_name]
    for transfer in transfers:
        line = f"{transfer['from']} pays {transfer['to']} {currency} {transfer['amount']}"
        bits.append(line)
    return " | ".join(bits)
