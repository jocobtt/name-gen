<template>
  <div class="model">
    <h1>👶🏻 Generate a Baby Name </h1>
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

export default {
  name: "RnnModel",
  data() {
    return {
      gender: "",
      modelOutput: "",
    };
  },
  methods: {
    async generateName() {
      try {
        const response = await axios.post(
          "http://localhost:8080/rnn", // change this to your API endpoint URL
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
#app {
  font-family: Avenir, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-align: center;
  color: #2c3e50;
  max-width: 720px;
  margin: 100px auto;
  padding: 0 20px;
}
svg {
  /* important for responsiveness */
  display: block;
  fill: none;
  stroke: none;
  width: 100%;
  height: 100%;
  overflow: visible;
}
.buttons {
  margin-top: 2rem;
}
</style>