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
        this.modelOutput = "You are going to be grandparents!";
      } else if (this.gender === "girl") {
        this.modelOutput = "You are going to be grandparents!";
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