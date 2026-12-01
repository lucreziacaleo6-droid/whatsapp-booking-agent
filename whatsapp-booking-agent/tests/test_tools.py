ALICE = "whatsapp:+393331111111"
BOB = "whatsapp:+393332222222"


def book(tools, phone=ALICE, **overrides):
    args = {"service_id": "cut", "date": "2026-12-02", "time": "10:00", "customer_name": "Alice"}
    args.update(overrides)
    return tools.run("book_appointment", args, phone)


def test_list_services(tools):
    ids = [s["service_id"] for s in tools.run("list_services", {}, ALICE)["services"]]
    assert ids == ["cut", "cut_blowdry", "colour", "highlights"]


def test_booking_removes_the_slot(tools):
    before = tools.run("check_availability", {"service_id": "cut", "date": "2026-12-02"}, ALICE)
    assert "10:00" in before["free_times"]

    result = book(tools)
    assert result["booked"] is True and result["ends"] == "10:30"

    after = tools.run("check_availability", {"service_id": "cut", "date": "2026-12-02"}, ALICE)
    assert "10:00" not in after["free_times"]
    assert "09:30" in after["free_times"] and "10:30" in after["free_times"]


def test_double_booking_is_refused(tools):
    book(tools)
    second = book(tools, phone=BOB, customer_name="Bob", time="09:30", service_id="cut_blowdry")
    assert "already taken" in second["error"]


def test_closed_day_is_explained(tools):
    result = tools.run("check_availability", {"service_id": "cut", "date": "2026-12-07"}, ALICE)
    assert result["free_times"] == [] and result["note"] == "closed on this day"


def test_bad_inputs_become_errors_not_crashes(tools):
    assert (
        "unknown service_id"
        in tools.run("check_availability", {"service_id": "nails", "date": "2026-12-02"}, ALICE)["error"]
    )
    assert "YYYY-MM-DD" in tools.run("check_availability", {"service_id": "cut", "date": "friday"}, ALICE)["error"]
    assert "HH:MM" in book(tools, time="ten")["error"]
    assert "name" in book(tools, customer_name="  ")["error"]
    assert "invalid arguments" in tools.run("check_availability", {"service_id": "cut"}, ALICE)["error"]
    assert "unknown tool" in tools.run("delete_everything", {}, ALICE)["error"]


def test_outside_opening_hours_is_refused(tools):
    assert "outside opening hours" in book(tools, time="13:30")["error"]


def test_customers_only_see_and_cancel_their_own_bookings(tools):
    alice_booking = book(tools)["booking_id"]
    book(tools, phone=BOB, customer_name="Bob", time="11:00")

    alice_list = tools.run("list_my_bookings", {}, ALICE)["bookings"]
    assert [b["booking_id"] for b in alice_list] == [alice_booking]

    # Bob cannot cancel Alice's booking, even if he knows the id.
    assert "error" in tools.run("cancel_booking", {"booking_id": alice_booking}, BOB)
    assert tools.run("list_my_bookings", {}, ALICE)["bookings"]

    assert tools.run("cancel_booking", {"booking_id": alice_booking}, ALICE)["cancelled"] is True
    assert tools.run("list_my_bookings", {}, ALICE)["bookings"] == []
