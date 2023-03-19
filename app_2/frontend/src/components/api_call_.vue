<template>
  <div>
    <input v-model="inputValue" placeholder="Enter your input" />
    <button @click="callModel">Call Model</button>
    <div v-if="modelOutput">
      <p>The top 5 generated baby names are: {{ modelOutput }}</p>
    </div>
  </div>
</template>

<script>
import axios from "axios";

export default {
  data() {
    return {
      inputValue: "",
      modelOutput: "",
    };
  },
  methods: {
    async callModel() {
      try {
        const response = await axios.post(
          "http://localhost:5000/predict", // change this to your API endpoint URL
          { input: this.inputValue }
        );
        this.modelOutput = response.data.output;
      } catch (error) {
        console.log(error);
      }
    },
  },
};
</script>