FROM public.ecr.aws/docker/library/node:24-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM public.ecr.aws/docker/library/node:24-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# NEXT_PUBLIC_* values are inlined at build time (.env is not copied into the image).
ARG NEXT_PUBLIC_LINE_OA_URL=""
ENV NEXT_PUBLIC_LINE_OA_URL=$NEXT_PUBLIC_LINE_OA_URL NEXT_TELEMETRY_DISABLED=1
# Version skew protection (5 Dec: pages opened before a deploy called Server Actions that no longer
# existed): a new deployment id per image build, so a tab from the old build reloads on its next
# navigation (next.config deploymentId docs). DEPLOYMENT_ID may be passed; default = build time.
ARG DEPLOYMENT_ID=""
RUN NEXT_DEPLOYMENT_ID="${DEPLOYMENT_ID:-b$(date +%s)}" npm run build

FROM public.ecr.aws/docker/library/node:24-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
COPY --from=build --chown=node:node /app/request-log.cjs ./request-log.cjs
USER node
EXPOSE 3000
# One JSON log line per request (CloudWatch Logs + EMF metrics), see request-log.cjs
CMD ["node", "--require", "./request-log.cjs", "server.js"]
