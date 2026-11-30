# Web

The web app, built with Next.js, React and TypeScript.

To start it, follow the [project setup](../README.md).
Changes reload automatically.

## Settings

These go in `web/.env.local`.

| Setting | What it's for |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | Backend address. Default: `http://localhost:18000` |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL. Use the same project as the backend |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Supabase publishable key |

Anyone can see these values in the browser, so **never put secrets here**. That includes
the service role key and the database password.

After changing a setting, restart the web app. For production, build it again.

## Accounts

An admin creates accounts with the backend's `/auth/signup`. There is no public sign-up.

To log in, you need both:

- a Supabase login
- an active profile in the `users` table with the same ID

`/auth/signup` creates both.

## What works now

- Login and logout.
- Students can take a selfie and check it against their enrolled face.
- Light and dark themes.

Taking attendance isn't built yet.

## Checks

Run these from `web/`:

```bash
npm run lint
npx --no-install next typegen
npx --no-install tsc --noEmit
npm run build
```

## Folders

| Path | What's in it |
| --- | --- |
| `src/app/` | Pages and styles |
| `src/lib/supabase.ts` | Supabase login |
