# The web application, built once and served as static files.
#
# nginx also proxies /api to the API container, so the browser sees one
# origin. That is not a convenience: the session is an http-only cookie,
# and one origin means it is sent without cross-site rules to get wrong.

FROM node:22-alpine AS build
WORKDIR /srv

COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY . .
# Empty base URL: requests go to the same origin, and nginx forwards them.
ENV VITE_API_BASE_URL=""
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /srv/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
