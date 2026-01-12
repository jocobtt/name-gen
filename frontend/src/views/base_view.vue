<template>
    <div id="app">
      <h1>👶 Baby Name Generator</h1>
      <input v-model="gender" placeholder="Enter gender of baby" />
      <div class="buttons">
        <button @click="generateName">Generate Name</button>
      </div>
      <div v-if="modelOutput">
        <p> Your generated name is: {{ modelOutput }} </p>
        <!-- change this to instead be a directory of sorts and intro -->
      </div>
    </div>
  </template>
  
  <script>
  export default {
    name: "App",
    data() {
      return {
        gender: "",
        modelOutput: "",
      };
    },
    methods: {
      generateName() {
        if (this.gender === "boy") {
          this.modelOutput = "Tom";
        } else if (this.gender === "girl") {
          this.modelOutput = "Mary";
        }
      },
    },
  };
  </script>