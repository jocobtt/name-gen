<template>
  <div class="model">
    <h1>👶 Generate a Name With LLM's </h1>
    <h2>Input gender here</h2>
    <div class="input-container">
      <input type="text" v-model="gender" class="form-control" placeholder="Enter gender of baby" />
    </div>
    <div class="buttons">
      <button @click="generateName">Generate Name!</button>
    </div>
    <Transition name="fade">
    <div v-if="modelOutput">
      <p>The generated baby name is: {{ modelOutput }}</p>
    </div>
  </Transition>
  </div>
</template>

<script>
//import axios from "axios";
import { HfInference } from "@huggingface/inference";
if (process.env.VERCEL_ENV) {
  const hf = new HfInference(import.meta.env.VITE_HF_API_KEY);
} else {
  const hf = new HfInference(import.meta.env.VITE_HF_API_KEY);
};


export default {
  name: "HuggingFace",
  data() {
    return {
      gender: "",
      modelOutput: "",
    };
  },
  methods: {
    async generateName() {
      try {
        console.log("gender:", this.gender)
        const response = await hf.textGeneration({
          model: "gpt2",
          inputs: `Generate 5 names for a baby ${gender}.`
        });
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

.input-container {
  display: flex;
  justify-content: center;
  margin-bottom: 1rem;
}

input.form-control {
  width: 100%;
  max-width: 500px;
  padding: 0.5rem 1rem;
  font-size: 1rem;
  border: 2px solid #ced4da;
  border-radius: 5px;
  outline: none;
}

input.form-control:focus {
  border-color: #80bdff;
  box-shadow: 0 0 0 0.2rem rgba(0, 123, 255, 0.25);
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