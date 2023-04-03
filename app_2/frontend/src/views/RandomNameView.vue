<template>
  <div class="model">
      <h1>👶 Generate a Baby Name Using LLM's </h1>
          <h2>Input gender here</h2>
          <!-- <label for="gender">Gender: </label> -->
            <input type="text" v-model="gender" class="form-control" placeholder="Enter gender of baby"/>
        <div class="buttons">
          <button @click="generateName">Generate Name!</button>
        </div>
        <div v-if="modelOutput">
          <p>The generated baby name is: {{ modelOutput }}</p>
        </div>
        <!-- <div class="model__content__right__description">
          <p>This model is a randomly generated name using Large Language Models!</p>
        </div> -->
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