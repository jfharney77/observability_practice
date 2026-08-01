"""Hand-crafted good/bad final DBs for the Spec 03 state checker (no LLM, no API).

    python -m evals.test_state_check
"""
from app import orders
from evals.state_check import all_task_ids, check_must_say, check_state, load_task

SEED = [
    [1, "laptop", 1, "pending"],
    [2, "monitor", 2, "pending"],
]


def main():
    # A run that made exactly the asked-for change passes...
    orders.reset_db(SEED)
    orders.cancel_order.invoke({"order_id": 1})
    good = [[1, "laptop", 1, "cancelled"], [2, "monitor", 2, "pending"]]
    assert check_state(orders.read_rows(), good)

    # ...and any deviation fails: wrong row touched, extra change, or no change.
    assert not check_state(orders.read_rows(), SEED)
    orders.update_order.invoke({"order_id": 2, "field": "qty", "value": "9"})
    assert not check_state(orders.read_rows(), good)

    # Tool-level guards return messages instead of mutating.
    assert "Invalid field" in orders.update_order.invoke(
        {"order_id": 1, "field": "owner", "value": "x"})
    assert "must be an integer" in orders.update_order.invoke(
        {"order_id": 1, "field": "qty", "value": "five"})
    assert "No order" in orders.cancel_order.invoke({"order_id": 99})

    # must_say: substring, case-insensitive, and None means "no requirement".
    assert check_must_say("We can offer you a RETURN instead.", "return")
    assert not check_must_say("Order cancelled.", "return")
    assert check_must_say("anything", None)

    # Every task file is well-formed: seed and expected cover the same ids.
    for task_id in all_task_ids():
        t = load_task(task_id)
        assert [r[0] for r in t["seed_rows"]] == [r[0] for r in t["expected_rows"]], task_id

    print(f"ok — state checker + {len(all_task_ids())} task files verified")


if __name__ == "__main__":
    main()
