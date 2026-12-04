FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit
COPY . .

FROM build AS development
EXPOSE 8080
CMD ["./node_modules/.bin/vite", "--host", "0.0.0.0", "--port", "8080", "--strictPort"]

FROM build AS production-build
RUN npm run build
FROM nginx:stable-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=production-build /app/dist /usr/share/nginx/html
