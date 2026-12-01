"""A small calculator, so the model never does arithmetic itself.

Language models are unreliable at maths. The agent hands the numbers to this
file and reports the result it gets back.
"""

OPERATIONS = {
    "percent_change": "(new - old) / old * 100. inputs: [old, new]",
    "margin_percent": "part / whole * 100, such as net income / revenue. inputs: [part, whole]",
    "ratio": "a / b. inputs: [a, b]",
    "difference": "a - b. inputs: [a, b]",
    "sum": "adds the inputs. inputs: two or more numbers",
    "cagr_percent": "compound annual growth rate: ((end / start) ^ (1 / years) - 1) * 100. inputs: [start, end, years]",
}


def calculate(operation, values):
    """Returns (result, kind) where kind is 'percent', 'ratio' or 'amount'.

    Raises ValueError with a message the model can read.
    """
    if operation not in OPERATIONS:
        raise ValueError(f"Unknown operation '{operation}'. Available: {', '.join(OPERATIONS)}.")
    expected = {"sum": None, "cagr_percent": 3}.get(operation, 2)
    if expected is not None and len(values) != expected:
        raise ValueError(f"{operation} needs exactly {expected} inputs.")
    if expected is None and len(values) < 2:
        raise ValueError("sum needs at least two inputs.")

    if operation == "percent_change":
        old, new = values
        if old == 0:
            raise ValueError("Cannot compute a percent change from zero.")
        return (new - old) / abs(old) * 100, "percent"
    if operation == "margin_percent":
        part, whole = values
        if whole == 0:
            raise ValueError("Cannot divide by zero.")
        return part / whole * 100, "percent"
    if operation == "ratio":
        a, b = values
        if b == 0:
            raise ValueError("Cannot divide by zero.")
        return a / b, "ratio"
    if operation == "difference":
        return values[0] - values[1], "amount"
    if operation == "sum":
        return sum(values), "amount"

    start, end, years = values
    if start <= 0 or end <= 0 or years <= 0:
        raise ValueError("cagr_percent needs a positive start, end and number of years.")
    return ((end / start) ** (1 / years) - 1) * 100, "percent"
