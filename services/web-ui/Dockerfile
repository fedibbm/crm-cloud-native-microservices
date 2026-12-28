FROM nginx:1.27-alpine
ENV API_GATEWAY_HOST=api-gateway
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY index.html style.css app.js /usr/share/nginx/html/
EXPOSE 8080
