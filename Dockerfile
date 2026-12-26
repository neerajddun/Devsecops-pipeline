
# Stage 1: Build React application
FROM node:22-alpine AS build

WORKDIR /app

# Copy dependency files
COPY package*.json ./

# Install dependencies
RUN npm ci

# Copy application source
COPY . .

# Create production build
RUN npm run build


# Stage 2: Nginx production server
FROM nginx:alpine

# Patch BusyBox CVEs still present in the base image
RUN apk upgrade --no-cache busybox busybox-binsh ssl_client

# Copy React production build
COPY --from=build /app/build /usr/share/nginx/html

# Start Nginx
CMD ["nginx", "-g", "daemon off;"]

