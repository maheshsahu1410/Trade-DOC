FROM node:20-alpine 

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci 
# not using npm install because it is slow 

COPY . .

ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

RUN npm run build 

EXPOSE 3000

CMD ["npm","run","start"]
