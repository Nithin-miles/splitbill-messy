from app.currency_utils import format_paise, to_paise


def split_paise(total, count):
    """Split total paise equally in whole rupees; each leftover rupee goes to the earliest names."""
    base = (total // (count * 100)) * 100
    shares = [base] * count
    left = total - base * count
    index = 0
    while left >= 100:
        shares[index] += 100
        left -= 100
        index += 1
    shares[0] += left  # any sub-rupee remainder (amounts with paise) goes to the first name
    return shares


def balances_for(expenses, members):
    balances = {member: 0 for member in members}
    for expense in expenses:
        amount = to_paise(expense["amount"])
        participants = expense["participants"] or list(members)
        shares = split_paise(amount, len(participants))
        balances[expense["payer"]] += amount
        for person, share in zip(participants, shares, strict=True):
            balances[person] -= share
    return balances


def settle(expenses, members):
    balances = balances_for(expenses, members)
    debtors = [[-balances[name], name] for name in members if balances[name] < 0]
    creditors = [[balances[name], name] for name in members if balances[name] > 0]
    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        paid = min(debtors[i][0], creditors[j][0])
        transfers.append(
            {"from": debtors[i][1], "to": creditors[j][1], "amount": format_paise(paid)}
        )
        debtors[i][0] -= paid
        creditors[j][0] -= paid
        if debtors[i][0] == 0:
            i += 1
        if creditors[j][0] == 0:
            j += 1
    return transfers
