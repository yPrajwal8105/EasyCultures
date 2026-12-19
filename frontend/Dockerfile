FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
RUN rm /etc/nginx/conf.d/default.conf
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
ENV NGINX_ENVSUBST_FILTER="^(PORT|BACKEND_URL|AI_SERVICE_URL)$"
ENV PORT=80
ENV BACKEND_URL=http://backend:8080
ENV AI_SERVICE_URL=http://ai:8000
EXPOSE 80
