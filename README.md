# WEAISO-V2
 

Build a production-grade SaaS web application for AI-powered brand intelligence and auditing in Bangladesh. The platform combines Brave Search, Perplexity Sonar Pro, and Claude APIs to generate comprehensive brand audit reports.

## User Review Required

> [!IMPORTANT]
> **API Keys Required**: You must have valid API keys for:
> - `BRAVE_API_KEY` — Brave Search API
> - `PERPLEXITY_API_KEY` — Perplexity Sonar Pro
> - `ANTHROPIC_API_KEY` — Claude API
> - Firebase project credentials (all `NEXT_PUBLIC_FIREBASE_*` vars)

> [!WARNING]
> **Firebase Project**: This plan assumes you have an existing Firebase project. If not, we'll create one during setup. You'll need Firebase CLI installed and authenticated.

> [!IMPORTANT]
> **Tailwind CSS Version**: The spec requests Tailwind CSS v3. Since `create-next-app@latest` may default to Tailwind v4, we'll pin to v3 during setup.

## Proposed Changes

### Phase 1: Project Scaffolding & Configuration
- [NEW] Project initialization via `npx create-next-app` (TypeScript, Tailwind v3, ESLint)
- [NEW] Configure Tailwind v3, install `shadcn/ui`, `firebase`, `recharts`, `@react-pdf/renderer`, `zustand`, `uuid`
- [NEW] `.env.local.example`
- [NEW] `tailwind.config.ts` (Custom palette: Deep navy, electric teal, soft white, amber, rose, emerald; Fonts: Inter + Sora)

### Phase 2: Type System & Schemas
- [NEW] `src/types/index.ts` (All TS interfaces)
- [NEW] `src/lib/schemas/brand-audit-schema.ts`

### Phase 3: Firebase Configuration
- [NEW] `src/lib/firebase.ts`
- [NEW] `src/lib/firebase-admin.ts`
- [NEW] `src/lib/auth-context.tsx`

### Phase 4: API Routes (Backend)
- [NEW] `src/app/api/brands/route.ts` & `[slug]/route.ts`
- [NEW] `src/app/api/audit/start/route.ts`
- [NEW] `src/app/api/audit/stream/route.ts` (3-stage pipeline: Brave -> Perplexity -> Claude)
- [NEW] `src/app/api/audit/[id]/route.ts`
- [NEW] `src/lib/api/brave-search.ts`, `src/lib/api/perplexity.ts`, `src/lib/api/claude.ts`

### Phase 5: Core UI Components
- [NEW] Global Layout (`sidebar.tsx`, `header.tsx`, `app-layout.tsx`)
- [NEW] Brand Components (`brand-card.tsx`, `brand-search.tsx`, `submit-brand-modal.tsx`)
- [NEW] Audit Components (`score-gauge.tsx`, `dimension-bars.tsx`, `sentiment-chart.tsx`, `competitor-chart.tsx`, `digital-footprint.tsx`, `findings-grid.tsx`, `recommendations-list.tsx`, `sources-list.tsx`, `progress-tracker.tsx`, `pdf-report.tsx`)

### Phase 6: Web Pages
- [NEW] `src/app/brands/page.tsx` (Directory)
- [NEW] `src/app/brands/[slug]/page.tsx` (Profile)
- [NEW] `src/app/brands/[slug]/audit/[auditId]/page.tsx` (Core Report Page)
- [NEW] `src/app/page.tsx` (Landing Page)
- [NEW] `src/app/auth/login/page.tsx` & `src/app/auth/signup/page.tsx`
- [NEW] `src/middleware.ts` (Route protection)
- [NEW] `src/app/dashboard/page.tsx`

### Phase 7: Seed Data & Utilities
- [NEW] `scripts/seed.ts`
- [NEW] SEO files (`robots.ts`, `sitemap.ts`)
- [NEW] Error pages (`not-found.tsx`, `error.tsx`)
- [NEW] `README.md`


## Verification Plan

### Automated Tests
- `npm run build` — Verify the project compiles without errors
- `npm run lint` — ESLint passes with no errors

### Manual Verification
- Browser test: Navigate to `/` and verify landing page renders
- Browser test: Navigate to `/brands` and verify directory loads with seed data
- Browser test: Navigate to `/auth/login` and verify auth form renders
- API test: GET `/api/brands` returns paginated brand list
