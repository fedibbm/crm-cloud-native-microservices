FROM eclipse-temurin:17-jre
RUN useradd --system --create-home app
USER app
WORKDIR /app
COPY target/app.jar app.jar
EXPOSE 8080
ENV PORT=8080 JAVA_OPTS="-XX:MaxRAMPercentage=75 -Xss512k"
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar app.jar"]
