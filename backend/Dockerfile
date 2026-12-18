FROM eclipse-temurin:25-jdk AS build
WORKDIR /app
COPY pom.xml .
COPY src src
RUN ./mvnw -q -DskipTests package || (apt-get update && apt-get install -y maven >/dev/null && mvn -q -DskipTests package)

FROM eclipse-temurin:25-jre
WORKDIR /app
COPY --from=build /app/target/easycultures-0.1.0.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java","-jar","app.jar"]
