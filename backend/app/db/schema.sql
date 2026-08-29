PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS keiyoushi_extensions (
    package_name TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    content_warning TEXT NOT NULL,
    apk_url TEXT,
    jar_url TEXT,
    icon_url TEXT,
    version_name TEXT,
    version_code TEXT,
    raw_json TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS keiyoushi_sources (
    id TEXT NOT NULL,
    package_name TEXT NOT NULL,
    name TEXT NOT NULL,
    language TEXT NOT NULL,
    home_url TEXT,
    PRIMARY KEY (package_name, id),
    FOREIGN KEY (package_name) REFERENCES keiyoushi_extensions(package_name) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    package_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    name TEXT NOT NULL,
    lang TEXT NOT NULL,
    icon_url TEXT,
    home_url TEXT,
    is_nsfw INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    order_idx INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS library_manga (
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id)
);

CREATE TABLE IF NOT EXISTS reading_progress (
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    last_page INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id)
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);


CREATE INDEX IF NOT EXISTS idx_ke_sources_pkg ON keiyoushi_sources(package_name);
CREATE INDEX IF NOT EXISTS idx_ke_sources_lang ON keiyoushi_sources(language);
CREATE INDEX IF NOT EXISTS idx_sources_lang_nsfw ON sources(lang, is_nsfw);
CREATE INDEX IF NOT EXISTS idx_library_added ON library_manga(added_at DESC);
CREATE INDEX IF NOT EXISTS idx_progress_updated ON reading_progress(updated_at DESC);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Replace library_manga with user_id column using table-recreate pattern
CREATE TABLE IF NOT EXISTS library_manga_new (
    user_id INTEGER NOT NULL DEFAULT 1,
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, source_id, manga_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
INSERT INTO library_manga_new SELECT 1, source_id, manga_id, added_at FROM library_manga;
DROP TABLE library_manga;
ALTER TABLE library_manga_new RENAME TO library_manga;

-- Replace reading_progress with user_id column using table-recreate pattern
CREATE TABLE IF NOT EXISTS reading_progress_new (
    user_id INTEGER NOT NULL DEFAULT 1,
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    last_page INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, source_id, manga_id, chapter_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
INSERT INTO reading_progress_new SELECT 1, source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at FROM reading_progress;
DROP TABLE reading_progress;
ALTER TABLE reading_progress_new RENAME TO reading_progress;

-- Replace app_settings with user_id column using table-recreate pattern
CREATE TABLE IF NOT EXISTS app_settings_new (
    user_id INTEGER NOT NULL DEFAULT 1,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, key),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
INSERT INTO app_settings_new SELECT 1, key, value, updated_at FROM app_settings;
DROP TABLE app_settings;
ALTER TABLE app_settings_new RENAME TO app_settings;

CREATE INDEX IF NOT EXISTS idx_library_user ON library_manga(user_id);
CREATE INDEX IF NOT EXISTS idx_progress_user ON reading_progress(user_id);
CREATE INDEX IF NOT EXISTS idx_settings_user ON app_settings(user_id);
