This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

From `frontend/`, copy `.env.example` to `.env.local` and set
`NEXT_PUBLIC_API_BASE_URL` to the FastAPI base URL that the browser can reach.
The local default in the example is `http://127.0.0.1:8000`. Restart the
development server after changing the URL. For production, set it before
building and rebuild the frontend when the value changes.

Start FastAPI and configure the allowed frontend origins using the
[backend setup instructions](../backend/README.md). Then run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

## Frontend structure

The route in `src/app/page.tsx` renders the workspace shell. Use `src/workspace` for hash navigation and actions that coordinate multiple features, such as opening an agent chat from a ticket.

Each directory in `src/features` owns its API functions and types. The coding, requirements, and technical-lead workspaces keep session state and actions in feature hooks. Reusable UI and session loading live in `src/shared`, and JSON requests use `src/lib/http.ts`.

Run `npm test` for regression tests, `npm run lint` for static checks, and `npm run build` for the production build.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
