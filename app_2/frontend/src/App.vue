<template>
  <div id="app">
    <h1>👶 Baby Name Generator</h1>
    <input v-model="inputValue" placeholder="Enter the gender of the baby" />
    <div class="buttons">
      <button @click="printHello">Generate Name</button>
    </div>
    <div v-if="message">
      <p> Your generated name is: {{ message }} </p>
    </div>
  </div>
</template>

<script>
export default {
  data() {
    return {
      inputValue: "",
      message: "",
    };
  },
  methods: {
    printHello() {
      if (this.inputValue === "boy") {
        this.message = "Tom";
      } else if (this.inputValue === "girl") {
        this.message = "Mary";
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
  background: #eee;
}
.buttons {
  margin-top: 2rem;
}
</style>
