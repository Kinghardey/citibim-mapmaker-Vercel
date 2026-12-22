# Deploy
1. Supabase: create a project, run supabase.sql in the SQL editor, turn off public sign-ups, and add each team member under Authentication > Users.
2. Push this folder to a private GitHub repository.
3. Vercel project A: root directory `renderer`. Variables: SUPABASE_URL, SUPABASE_ANON_KEY, WEB_ORIGIN (project B's address, no trailing slash).
4. Fill in web/config.js, then Vercel project B: root directory `web`, preset "Other".
5. Set WEB_ORIGIN on project A once B's address is known, and redeploy A.

Not ported yet: AOI, extra layers, class styling, terrain, locator, shapefile zip, Earth Engine, full-quality download.
