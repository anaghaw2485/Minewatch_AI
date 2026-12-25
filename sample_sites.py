"""Well-known open-pit mines, added to a new database so the app has real places
to show. Coordinates are approximate pit centres; check them on the map before
relying on them.

Add any that are missing to an existing database (local, or Turso when .env
has its URL and token):

    python sample_sites.py
"""
from dotenv import load_dotenv

# (site_code, site_name, location, description, latitude, longitude)
SAMPLE_SITES = [
    ("IN_JHARIA", "Jharia Coalfield", "Jharkhand, India",
     "Coal. Large open-cast coal mining area near Dhanbad.", 23.75, 86.42),
    ("IN_GEVRA", "Gevra Open Cast Mine", "Chhattisgarh, India",
     "Coal. One of the largest open-cast coal mines in Asia.", 22.33, 82.60),
    ("US_BINGHAM", "Bingham Canyon Mine", "Utah, USA",
     "Copper. One of the deepest open-pit mines in the world.", 40.523, -112.151),
    ("CL_CHUQUI", "Chuquicamata", "Antofagasta, Chile",
     "Copper. Very large open pit in the Atacama Desert.", -22.29, -68.90),
    ("CL_ESCONDIDA", "Escondida", "Antofagasta, Chile",
     "Copper. Among the highest-producing copper mines.", -24.27, -69.07),
    ("ID_GRASBERG", "Grasberg", "Central Papua, Indonesia",
     "Copper and gold. High-altitude mine; open pit and underground.", -4.053, 137.116),
    ("BR_CARAJAS", "Carajás (Serra Norte)", "Pará, Brazil",
     "Iron ore. Open pits inside the Amazon rainforest.", -6.07, -50.17),
    ("AU_SUPERPIT", "Super Pit", "Kalgoorlie, Western Australia",
     "Gold. Large open pit beside the town of Kalgoorlie.", -30.777, 121.504),
    ("AU_WHALEBACK", "Mount Whaleback", "Newman, Western Australia",
     "Iron ore. Large open pit in the Pilbara.", -23.36, 119.67),
    ("RU_MIR", "Mir Mine", "Sakha (Yakutia), Russia",
     "Diamonds. Very large pit beside the town of Mirny.", 62.527, 113.993),
    ("DE_HAMBACH", "Hambach Surface Mine", "North Rhine-Westphalia, Germany",
     "Lignite. Large brown coal mine; its expansion caused forest protests.", 50.91, 6.50),
    ("CO_CERREJON", "Cerrejón", "La Guajira, Colombia",
     "Coal. Large open-pit coal mine in northern Colombia.", 11.08, -72.67),
]


def insert_missing(conn):
    """Add the sample sites whose code is not in the table yet. Returns how many."""
    existing = {row[0] for row in conn.execute("SELECT site_code FROM mining_sites").fetchall()}
    missing = [site for site in SAMPLE_SITES if site[0] not in existing]
    conn.executemany(
        """
        INSERT INTO mining_sites
            (site_code, site_name, location, description, latitude, longitude)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        missing,
    )
    return len(missing)


def details(site):
    """Mining type and state of a sample site, from its description and location."""
    mining_type = site[3].split(".")[0]
    return {"mining_type": mining_type, "state": site[2].split(",")[0].strip()}


def fill_details(conn):
    """Give sample sites their mining type and state where those are still empty."""
    for site in SAMPLE_SITES:
        extra = details(site)
        conn.execute(
            "UPDATE mining_sites SET mining_type = ?, state = ? "
            "WHERE site_code = ? AND COALESCE(mining_type, '') = '' AND COALESCE(state, '') = ''",
            (extra["mining_type"], extra["state"], site[0]),
        )


# The three placeholder sites older versions started with, without coordinates.
OLD_PLACEHOLDERS = [
    ("India_03", "India Mining Site 03"),
    ("India_06", "India Mining Site 06"),
    ("America1", "America Mining Site 01"),
]


def remove_old_placeholders(conn):
    """Delete the old placeholder sites, but only those nobody has used or edited."""
    removed = 0
    for code, name in OLD_PLACEHOLDERS:
        row = conn.execute(
            "SELECT id FROM mining_sites WHERE site_code = ? AND site_name = ? "
            "AND latitude IS NULL AND longitude IS NULL",
            (code, name),
        ).fetchone()
        if row is None:
            continue
        site_id = row[0]
        used = any(
            conn.execute(f"SELECT 1 FROM {table} WHERE site_id = ? LIMIT 1", (site_id,)).fetchone()
            for table in ("analyses", "environmental_analyses", "environmental_alerts")
        )
        if not used:
            conn.execute("DELETE FROM mining_sites WHERE id = ?", (site_id,))
            removed += 1
    return removed


def main():
    load_dotenv()  # before database.py reads its settings
    from database import get_connection, initialize_database

    initialize_database()
    with get_connection() as conn:
        added = insert_missing(conn)
    print(f"Added {added} sample sites ({len(SAMPLE_SITES) - added} were already there).")


if __name__ == "__main__":
    main()
