"""Eden's default room types and rooms, created once when the module is installed.

Only missing records are created: a room type is matched by name, a room by its Sirvoy Room Name.
Rooms that staff later rename, re-type or delete are not touched again (this runs on install only).
"""

# Room type -> default capacity (editable per room afterwards)
ROOM_TYPES = {"Double": 2, "Twin": 2, "Suite": 4, "Bed": 1}

# (Odoo room name, Sirvoy Room Name, room type)
ROOMS = [
    ("Room 01", "Double 01", "Double"),
    ("Room 02", "Twin 02", "Twin"),
    ("Room 03", "Double 03", "Double"),
    ("Room 04", "Twin 04", "Twin"),
    ("Room 05", "Twin 05", "Twin"),
    ("Room 06", "Double 06", "Double"),
    ("Room 07", "Double 07", "Double"),
    ("Room 08", "Twin 08", "Twin"),
    ("Room 09", "Double 09", "Double"),
    ("Room 10", "Double 10", "Double"),
    ("Suite", "Suite", "Suite"),
] + [(f"Bed {n:02d}", f"Bed {n:02d}", "Bed") for n in range(1, 25)]


def post_init_hook(env):
    create_default_rooms(env)


def create_default_rooms(env):
    RoomType = env["hotel.room.type"]
    types = {}
    for name in ROOM_TYPES:
        types[name] = RoomType.search([("name", "=", name)], limit=1) or RoomType.create({"name": name})

    Room = env["hotel.room"].with_context(active_test=False)
    existing = set(Room.search([("sirvoy_room_name", "!=", False)]).mapped("sirvoy_room_name"))
    vals_list = [
        {
            "name": name,
            "sirvoy_room_name": sirvoy_name,
            "room_categ_id": types[type_name].id,
            "capacity": ROOM_TYPES[type_name],
            "isroom": True,
        }
        for name, sirvoy_name, type_name in ROOMS
        if sirvoy_name not in existing
    ]
    return Room.create(vals_list)
