# Multi-stage production build for the Next.js frontend.
#
# Stage 1 (builder): install deps and run `next build` to produce the
# optimized .next/ directory.
# Stage 2 (runner):  minimal image with only the production deps and
# the built artifacts; starts `next start` on port 3000.
#
# Why production mode: `next dev` compiles every route on first visit
# (1-2 seconds per route on cold cache). `next start` serves
# pre-compiled chunks in <200ms. The user reported 2-3s navigation
# delays; that matches dev-mode cold compiles exactly.
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY . .
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/package.json ./
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
EXPOSE 3000
CMD ["npm", "run", "start"]
