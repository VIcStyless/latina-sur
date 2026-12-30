# Página y versión web del juego: ficheros estáticos servidos con nginx
FROM nginx:stable-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html pagina.css /usr/share/nginx/html/
COPY fuentes /usr/share/nginx/html/fuentes
COPY img /usr/share/nginx/html/img
COPY video /usr/share/nginx/html/video
COPY juego /usr/share/nginx/html/juego
EXPOSE 8080
