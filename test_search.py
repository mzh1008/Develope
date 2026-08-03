import sys, site
sys.path.insert(0, r"D:\projects\dialect_develop\Develope\.venv\Lib\site-packages")
site.addsitedir(r"D:\projects\dialect_develop\Develope\.venv\Lib\site-packages")

# Manually test the search logic
import sqlite3

conn = sqlite3.connect(r"D:\projects\dialect_develop\Develope\dialect.db")
cur = conn.cursor()

# Test the search query as SQLAlchemy would generate it
keyword = "厘"
sql = "SELECT id, word, status FROM entry WHERE word LIKE ? AND status = ?"
params = (f"%{keyword}%", "approved")
cur.execute(sql, params)
results = cur.fetchall()
print(f"Search for '{keyword}': {len(results)} results")
for r in results:
    print(f"  id={r[0]} word='{r[1]}' status='{r[2]}'")

# Count total approved entries
cur.execute("SELECT COUNT(*) FROM entry WHERE status='approved'")
print(f"\nTotal approved entries: {cur.fetchone()[0]}")

# Count total entries
cur.execute("SELECT COUNT(*) FROM entry")
print(f"Total entries: {cur.fetchone()[0]}")

# Check entry categories
cur.execute("SELECT category, COUNT(*) FROM entry GROUP BY category")
for r in cur.fetchall():
    print(f"  category={r[0]}: {r[1]}")

conn.close()
