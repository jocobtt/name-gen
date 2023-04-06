<template>
  <div class="model">
    <h1>👶 Generate a Baby Name </h1>
    <h2>Input gender here</h2>
    <v-container fluid>
      <v-row>
        <v-col cols="12" class="text-center">
          <v-btn-toggle v-model="gender" mandatory>
            <v-btn value="girl">Girl</v-btn>
            <v-btn value="boy">Boy</v-btn>
            <v-btn value="unisex">Unisex</v-btn>
          </v-btn-toggle>
        </v-col>
      </v-row>
    </v-container>
    <div class="buttons">
      <v-btn color="blue" @click="generateName">Generate Name!</v-btn>
    </div>
    <Transition name="fade">
      <div v-if="modelOutput">
        <v-card class="mx-auto my-4" max-width="500">
          <v-card-title class="headline">Generated Baby Name:</v-card-title>
          <v-card-text class="text-center">{{ modelOutput }}</v-card-text>
        </v-card>
      </div>
  </Transition>
  </div>
</template>

<script>
import axios from "axios";
import dotenv from "dotenv";
dotenv.config();
// will eventually need some env variables for the API key

export default {
  name: "Random_Name",
  data() {
    return {
      gender: "",
      modelOutput: "",
    };
  },
  methods: {
    async generateName() {
      console.log("Gender", this.gender)
      try {
        const response = await axios.post(
          "http://localhost:5000/random_generator", // change this to your API endpoint URL
          { input: this.field1 }
        );
        this.modelOutput = response.data.output;
      } catch (error) {
        console.log(error);
      }
    },
  },
};
</script>

<style>
html,
body {
  height: 100%;
  margin: 0;
}

body {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

#app {
  /* Set the width to 80% for larger screens */
  width: 80%;
  /* Set the maximum width for smaller screens */
  max-width: 720px;
  font-family: 'Montserrat', sans-serif;
  text-align: center;
  color: #2c3e50;
  padding: 2rem;
  background-color: #f8f9fa;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

/* Your other styles remain the same */

/* Media query for extra small devices (phones) */
@media (max-width: 575.98px) {
  #app {
    width: 100%;
  }
}

/* Media query for small devices (tablets) */
@media (min-width: 576px) and (max-width: 767.98px) {
  #app {
    width: 90%;
  }
}
</style>