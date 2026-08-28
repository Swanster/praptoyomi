# PRD: Comic Reader Web Application

## 1. Overview
Build a web-based comic/manga reader application that integrates with the Keiyoushi extensions ecosystem. The application serves as a frontend interface that can consume extension data (source metadata, chapter lists, page files) to provide comic reading functionality.

## 2. Goals
- [ ] Web interface for browsing and reading comics
- [ ] Integration with Keiyoushi extension metadata (index.json) to discover available sources
- [ ] Chapter list rendering per extension source
- [ ] Page rendering with zoom/pan functionality
- [ ] Search across installed extensions
- [ ] NSFW content filtering (opt-in)
- [ ] Responsive design (horizontal 1920x1080 default, vertical 1080x1920 when requested)

## 3. User Stories
- As a user, I want to browse available comic sources from the Keiyoushi extension catalog
- As a user, I want to select a source and view its chapter list
- As a user, I want to read comic pages with navigation controls
- As a user, I want to search for specific titles across sources
- As a user, I want to toggle NSFW content visibility
- As a user, I want a responsive interface that adapts to my preferred layout

## 4. Technical Requirements
### 4.1 Frontend (Next.js 14+)
- Framework: Next.js 14 with App Router
- Language: TypeScript
- Styling: Tailwind CSS
- Component library: shadcn-ui or similar
- State management: React Query or SWR for data fetching
- Image handling: Next.js Image component with optimization

### 4.2 Backend (FastAPI)
- Framework: FastAPI (Python 3.12+)
- API endpoints for extension metadata consumption
- **SQLite database** (file-based, zero-config) for user preferences, reading history, cached extension data
- CORS configuration for frontend-backend communication
- Authentication (optional, per user preference)

### 4.3 Extension Integration
- Fetch and parse `https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json`
- Parse extension objects: name, package, version, sources (name, lang, id, baseUrl)
- Cache extension data locally in **SQLite** (no external DB needed)
- API to list available extensions/sources
- API to fetch source-specific chapter lists

### 4.4 Database Schema (SQLite)
- `users` table: id INTEGER PRIMARY KEY, email TEXT, preferences JSON
- `extensions` table: id INTEGER PRIMARY KEY, name TEXT, package_name TEXT, version TEXT, nsfw INTEGER, source_data JSON
- `chapters` table: id INTEGER PRIMARY KEY, extension_id INTEGER, title TEXT, url TEXT, number INTEGER, last_visited DATETIME
- `pages` table: id INTEGER PRIMARY KEY, chapter_id INTEGER, image_url TEXT, page_number INTEGER, thumb_url TEXT

### 4.5 API Endpoints
- `GET /api/extensions` — List all available extensions from Keiyoushi catalog
- `GET /api/extensions/:pkg/chapters` — Get chapter list for a specific extension package
- `GET /api/chapters/:chapterId/pages` — Get page list for a chapter
- `GET /api/search` — Search titles across extensions
- `GET /api/user/preferences` — User preference settings

### 4.6 Non-Functional Requirements
- Performance: Page load < 2s for chapter list, < 3s for first page
- Security: Input validation, XSS prevention, NSFW filtering
- Accessibility: WCAG AA compliance for core interfaces
- Reliability: Graceful degradation when extension API unavailable
- Scalability: Support 1,000+ concurrent users

## 5. Phase Plan

### Phase 1: Foundation (Weeks 1-2)
- [ ] Set up Next.js 14 project with TypeScript and Tailwind CSS
- [ ] Set up FastAPI project with **SQLite**
- [ ] Implement basic API proxy to Keiyoushi extension index
- [ ] Create database schema and migration scripts (using aiosqlite)
- [ ] Basic UI shell with navigation

### Phase 2: Extension Integration (Weeks 3-4)
- [ ] Implement extension catalog fetching and caching
- [ ] Extension listing page with filter options
- [ ] Chapter list retrieval and display
- [ ] NSFW content toggle

### Phase 3: Reader Feature (Weeks 5-6)
- [ ] Chapter reader with page navigation
- [ ] Image loading with Next.js optimization
- [ ] Reading history tracking
- [ ] Search functionality across sources

### Phase 4: Polish & Release (Weeks 7-8)
- [ ] Responsive design verification (horizontal/vertical)
- [ ] Performance optimization and caching
- [ ] Error handling and edge cases
- [ ] Documentation and deployment setup

## 6. Success Metrics
- Users can browse and select from 1,000+ extension sources
- Chapter lists load within 2 seconds
- Page rendering starts within 1 second of navigation
- 90%+ of installed extensions provide usable chapter data
- Mobile and desktop layouts both functional

## 7. Risks & Mitigations
| Risk | Mitigation |
|------|------------|
| Keiyoushi API rate limiting | Implement caching with TTL (24h), fallback static data |
| Extension APK availability changes | Parse index.json only; APK install is client-side |
| NSFW content mishandling | Explicit opt-in toggle, default off, clear labeling |
| Browser image caching issues | Use Next.js Image with proper `loading="lazy"` |
| Cross-origin resource policies | Configure CORS on FastAPI, use proxy where needed |

## 8. Dependencies
- Next.js 14, TypeScript, Tailwind CSS
- FastAPI, uvicorn, **aiosqlite** (async SQLite driver)
- **SQLite** (built into Python, no separate install)
- GitHub API access (for index.json fetch)
- Optional: Redis for caching layer (can use in-memory dict for dev)

## 9. Future Enhancements
- User accounts with reading lists
- Community-sourced extension ratings
- Dark/light theme switching
- Integration with external comic APIs (MangaDex, etc.)
- Plugin system for custom reader features