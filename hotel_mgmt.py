 
import os
import sqlite3
from datetime import datetime, date, timedelta
from contextlib import closing

DB_PATH = os.path.join(os.path.dirname(__file__), 'hotel.db')

# --------------------------- DB Utilities ---------------------------

def get_conn():
    return sqlite3.connect(DB_PATH)


def init_db():
    with closing(get_conn()) as conn:
        c = conn.cursor()
        c.execute("PRAGMA foreign_keys = ON;")

        c.execute(
            """
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT UNIQUE NOT NULL,
                type TEXT NOT NULL,
                price_per_night REAL NOT NULL CHECK(price_per_night >= 0),
                status TEXT NOT NULL DEFAULT 'AVAILABLE' -- AVAILABLE, OUT_OF_SERVICE
            );
            """
        )

        c.execute(
            """
            CREATE TABLE IF NOT EXISTS guests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT
            );
            """
        )

        c.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guest_id INTEGER NOT NULL,
                room_id INTEGER NOT NULL,
                check_in DATE NOT NULL,
                check_out DATE NOT NULL,
                nights INTEGER NOT NULL,
                price_per_night REAL NOT NULL,
                total_cost REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'BOOKED', -- BOOKED, CHECKED_IN, COMPLETED, CANCELLED
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(guest_id) REFERENCES guests(id) ON DELETE CASCADE,
                FOREIGN KEY(room_id) REFERENCES rooms(id) ON DELETE CASCADE
            );
            """
        )

        c.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER NOT NULL,
                amount REAL NOT NULL CHECK(amount >= 0),
                method TEXT NOT NULL, -- CASH, CARD, UPI, OTHER
                paid_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(booking_id) REFERENCES bookings(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()

# --------------------------- Helpers ---------------------------

def parse_date(s: str) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Invalid date format. Use YYYY-MM-DD.")


def daterange(d1: date, d2: date):
    """Yield dates [d1, d2)."""
    for n in range((d2 - d1).days):
        yield d1 + timedelta(n)


def input_nonempty(prompt: str) -> str:
    while True:
        val = input(prompt).strip()
        if val:
            return val
        print("Value cannot be empty. Try again.")


def input_float(prompt: str, min_val: float = 0.0) -> float:
    while True:
        try:
            v = float(input(prompt))
            if v < min_val:
                raise ValueError
            return v
        except ValueError:
            print(f"Enter a number >= {min_val}.")


def input_date(prompt: str) -> date:
    while True:
        try:
            return parse_date(input(prompt).strip())
        except ValueError as e:
            print(e)

# --------------------------- Core Operations ---------------------------

# Rooms

def add_room():
    number = input_nonempty("Room number (e.g., 101): ")
    rtype = input_nonempty("Type (Single/Double/Suite): ")
    price = input_float("Price per night: ", 0)
    with closing(get_conn()) as conn:
        c = conn.cursor()
        try:
            c.execute("INSERT INTO rooms(number, type, price_per_night) VALUES(?,?,?)", (number, rtype, price))
            conn.commit()
            print("✅ Room added.")
        except sqlite3.IntegrityError as e:
            print(f"❌ Could not add room: {e}")


def list_rooms():
    with closing(get_conn()) as conn:
        c = conn.cursor()
        rows = c.execute("SELECT id, number, type, price_per_night, status FROM rooms ORDER BY number").fetchall()
        if not rows:
            print("No rooms found.")
            return
        print("\nRooms:")
        print("ID | Number | Type   | Price | Status")
        print("-" * 45)
        for r in rows:
            print(f"{r[0]:<2} | {r[1]:<6} | {r[2]:<6} | {r[3]:<6.2f} | {r[4]}")
        print()


# Guests

def add_guest():
    name = input_nonempty("Guest name: ")
    phone = input("Phone (optional): ").strip()
    email = input("Email (optional): ").strip()
    with closing(get_conn()) as conn:
        c = conn.cursor()
        c.execute("INSERT INTO guests(name, phone, email) VALUES(?,?,?)", (name, phone, email))
        conn.commit()
        print("✅ Guest added.")


def list_guests():
    with closing(get_conn()) as conn:
        c = conn.cursor()
        rows = c.execute("SELECT id, name, phone, email FROM guests ORDER BY id DESC").fetchall()
        if not rows:
            print("No guests found.")
            return
        print("\nGuests:")
        print("ID | Name                | Phone         | Email")
        print("-" * 65)
        for g in rows:
            print(f"{g[0]:<2} | {g[1]:<19} | {g[2]:<13} | {g[3]}")
        print()


# Availability & Booking

def overlapping_bookings(conn, room_id: int, start: date, end: date):
    """Return bookings that overlap [start, end) for active statuses."""
    q = (
        "SELECT id, check_in, check_out, status FROM bookings "
        "WHERE room_id=? AND status IN ('BOOKED','CHECKED_IN') "
        "AND NOT (check_out<=? OR check_in>=?)"
    )
    return conn.execute(q, (room_id, start.isoformat(), end.isoformat())).fetchall()


def available_rooms(start: date, end: date):
    with closing(get_conn()) as conn:
        c = conn.cursor()
        rooms = c.execute("SELECT id, number, type, price_per_night, status FROM rooms WHERE status='AVAILABLE' ORDER BY number").fetchall()
        out = []
        for r in rooms:
            clashes = overlapping_bookings(conn, r[0], start, end)
            if not clashes:
                out.append(r)
        return out


def search_availability():
    print("\nSearch available rooms")
    start = input_date("Check-in (YYYY-MM-DD): ")
    end = input_date("Check-out (YYYY-MM-DD): ")
    if end <= start:
        print("❌ Check-out must be after check-in.")
        return
    rooms = available_rooms(start, end)
    if not rooms:
        print("No rooms available for the selected dates.")
        return
    print("\nAvailable rooms:")
    print("ID | Number | Type   | Price")
    print("-" * 35)
    for r in rooms:
        print(f"{r[0]:<2} | {r[1]:<6} | {r[2]:<6} | {r[3]:<6.2f}")


def create_booking():
    print("\nCreate booking")
    guest_id = int(input_nonempty("Guest ID: "))
    room_id = int(input_nonempty("Room ID: "))
    start = input_date("Check-in (YYYY-MM-DD): ")
    end = input_date("Check-out (YYYY-MM-DD): ")
    if end <= start:
        print("❌ Check-out must be after check-in.")
        return

    with closing(get_conn()) as conn:
        c = conn.cursor()
        # validate guest & room
        if not c.execute("SELECT id FROM guests WHERE id=?", (guest_id,)).fetchone():
            print("❌ Guest not found.")
            return
        room = c.execute("SELECT id, price_per_night, status FROM rooms WHERE id=?", (room_id,)).fetchone()
        if not room:
            print("❌ Room not found.")
            return
        if room[2] != 'AVAILABLE':
            print("❌ Room is not available (status != AVAILABLE).")
            return
        if overlapping_bookings(conn, room_id, start, end):
            print("❌ Room is already booked for these dates.")
            return

        nights = (end - start).days
        price = float(room[1])
        total = nights * price
        c.execute(
            """
            INSERT INTO bookings(guest_id, room_id, check_in, check_out, nights, price_per_night, total_cost)
            VALUES(?,?,?,?,?,?,?)
            """,
            (guest_id, room_id, start.isoformat(), end.isoformat(), nights, price, total)
        )
        conn.commit()
        bid = c.lastrowid
        print(f"✅ Booking created. ID: {bid}, Nights: {nights}, Total: {total:.2f}")


def list_bookings(filter_status: str | None = None):
    with closing(get_conn()) as conn:
        c = conn.cursor()
        q = (
            "SELECT b.id, g.name, r.number, b.check_in, b.check_out, b.status, b.total_cost "
            "FROM bookings b JOIN guests g ON b.guest_id=g.id JOIN rooms r ON b.room_id=r.id"
        )
        params = []
        if filter_status:
            q += " WHERE b.status=?"
            params.append(filter_status)
        q += " ORDER BY b.id DESC"
        rows = c.execute(q, params).fetchall()
        if not rows:
            print("No bookings found.")
            return
        print("\nBookings:")
        print("ID | Guest            | Room | In        | Out       | Status      | Total")
        print("-" * 80)
        for b in rows:
            print(f"{b[0]:<2} | {b[1]:<15} | {b[2]:<4} | {b[3]} | {b[4]} | {b[5]:<10} | {b[6]:.2f}")
        print()


def check_in():
    bid = int(input_nonempty("Booking ID to check-in: "))
    with closing(get_conn()) as conn:
        c = conn.cursor()
        b = c.execute("SELECT status FROM bookings WHERE id=?", (bid,)).fetchone()
        if not b:
            print("❌ Booking not found.")
            return
        if b[0] != 'BOOKED':
            print("❌ Only BOOKED bookings can be checked-in.")
            return
        c.execute("UPDATE bookings SET status='CHECKED_IN' WHERE id=?", (bid,))
        conn.commit()
        print("✅ Checked in.")


def check_out():
    bid = int(input_nonempty("Booking ID to check-out: "))
    with closing(get_conn()) as conn:
        c = conn.cursor()
        row = c.execute("SELECT status, total_cost FROM bookings WHERE id=?", (bid,)).fetchone()
        if not row:
            print("❌ Booking not found.")
            return
        status, total_cost = row
        if status not in ('BOOKED', 'CHECKED_IN'):
            print("❌ Only active bookings can be checked-out.")
            return
        # Ensure payments cover total (or warn)
        paid = c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE booking_id=?", (bid,)).fetchone()[0]
        balance = float(total_cost) - float(paid)
        if balance > 0:
            print(f"⚠️ Outstanding balance: {balance:.2f}. Record a payment before completing.")
            cont = input("Mark completed anyway? (y/N): ").strip().lower()
            if cont != 'y':
                return
        c.execute("UPDATE bookings SET status='COMPLETED' WHERE id=?", (bid,))
        conn.commit()
        print("✅ Checked out, booking completed.")


def record_payment():
    bid = int(input_nonempty("Booking ID: "))
    amount = input_float("Amount: ", 0.01)
    method = input_nonempty("Method (CASH/CARD/UPI/OTHER): ").upper()
    with closing(get_conn()) as conn:
        c = conn.cursor()
        if not c.execute("SELECT id FROM bookings WHERE id=?", (bid,)).fetchone():
            print("❌ Booking not found.")
            return
        c.execute("INSERT INTO payments(booking_id, amount, method) VALUES(?,?,?)", (bid, amount, method))
        conn.commit()
        # Show balance
        total = c.execute("SELECT total_cost FROM bookings WHERE id=?", (bid,)).fetchone()[0]
        paid = c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE booking_id=?", (bid,)).fetchone()[0]
        balance = float(total) - float(paid)
        print(f"✅ Payment recorded. Total: {total:.2f} | Paid: {paid:.2f} | Balance: {balance:.2f}")


# --------------------------- Reports ---------------------------

def report_occupancy():
    day = input_date("Date (YYYY-MM-DD): ")
    with closing(get_conn()) as conn:
        c = conn.cursor()
        total_rooms = c.execute("SELECT COUNT(*) FROM rooms WHERE status='AVAILABLE'").fetchone()[0]
        if total_rooms == 0:
            print("No available rooms configured.")
            return
        q = (
            "SELECT COUNT(DISTINCT room_id) FROM bookings "
            "WHERE status IN ('BOOKED','CHECKED_IN') AND ? >= check_in AND ? < check_out"
        )
        occupied = c.execute(q, (day.isoformat(), day.isoformat())).fetchone()[0]
        print(f"On {day.isoformat()}: {occupied}/{total_rooms} rooms occupied ({(occupied/total_rooms)*100:.1f}%).")


def report_revenue():
    start = input_date("Start date (YYYY-MM-DD): ")
    end = input_date("End date (YYYY-MM-DD): ")
    if end < start:
        print("❌ End must be on/after start.")
        return
    with closing(get_conn()) as conn:
        c = conn.cursor()
        q = (
            "SELECT DATE(paid_at), SUM(amount) FROM payments "
            "WHERE DATE(paid_at) BETWEEN ? AND ? GROUP BY DATE(paid_at) ORDER BY DATE(paid_at)"
        )
        rows = c.execute(q, (start.isoformat(), end.isoformat())).fetchall()
        total = sum(r[1] for r in rows) if rows else 0
        print("\nRevenue by day:")
        if not rows:
            print("(no payments)")
        else:
            for r in rows:
                print(f"{r[0]} : {r[1]:.2f}")
        print(f"Total: {total:.2f}\n")


# --------------------------- Menu & Main ---------------------------

MENU = """
================ HOTEL MANAGEMENT ================
1.  Add Room
2.  List Rooms
3.  Add Guest
4.  List Guests
5.  Search Availability
6.  Create Booking
7.  List Bookings (all)
8.  List Bookings (BOOKED)
9.  Check-in
10. Check-out
11. Record Payment
12. Report: Occupancy on a date
13. Report: Revenue between dates
0.  Exit
=================================================
"""

def main():
    init_db()
    while True:
        print(MENU)
        choice = input("Choose an option: ").strip()
        try:
            if choice == '1':
                add_room()
            elif choice == '2':
                list_rooms()
            elif choice == '3':
                add_guest()
            elif choice == '4':
                list_guests()
            elif choice == '5':
                search_availability()
            elif choice == '6':
                create_booking()
            elif choice == '7':
                list_bookings()
            elif choice == '8':
                list_bookings('BOOKED')
            elif choice == '9':
                check_in()
            elif choice == '10':
                check_out()
            elif choice == '11':
                record_payment()
            elif choice == '12':
                report_occupancy()
            elif choice == '13':
                report_revenue()
            elif choice == '0':
                print("Goodbye!")
                break
            else:
                print("Invalid choice. Try again.")
        except Exception as e:
            print(f"Error: {e}")


if __name__ == '__main__':
    main()