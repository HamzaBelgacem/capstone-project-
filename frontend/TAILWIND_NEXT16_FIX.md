# Tailwind / Next.js 16 fix

This frontend uses Tailwind CSS v4. The PostCSS plugin is `@tailwindcss/postcss`, not `tailwindcss`.

If you see this error:

```text
It looks like you're trying to use `tailwindcss` directly as a PostCSS plugin.
```

run:

```bash
npm install -D @tailwindcss/postcss
npm run dev
```

The required files are already patched:

- `postcss.config.mjs`
- `app/globals.css`
- `package.json`
