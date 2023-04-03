FROM node:14.17.6-alpine3.14 as builder

WORKDIR /usr/src/app

# Copy code 
COPY src ./

# Copy package.json and package-lock.json files into the working directory
COPY package*.json ./

# Install the dependencies
RUN npm install

# Copy the rest of the application code into the working directory
COPY . .

# Expose the port that the API will run on
EXPOSE 3000

# Start the Express.js API
CMD ["npm", "start"]