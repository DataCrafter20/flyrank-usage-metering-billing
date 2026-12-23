from pathlib import Path

path = Path("migrations/env.py")
content = path.read_text(encoding="utf-8")

import_line = "import app.models  # noqa: F401 - registers models with SQLAlchemy metadata\n"

if import_line not in content:
    content = content.replace(
        "from app.db.base import Base\n",
        "from app.db.base import Base\n" + import_line,
    )

path.write_text(content, encoding="utf-8")
print("Model registration added to Alembic.")
