<template>
  <div id="app">
  <h1>👶 Baby Name Generator</h1>
  <div class = "buttons">
    <button @click="printHello"></button>
  </div>
  <p> Your message is: {{ message }} </p>
  </div>


   <!--
   <input v-model="message" placeholder="Enter the gender of the baby" />
    <div class = "buttons">
      <button @click="getBabyName">Generate Name</button>
    </div>
    <p> Name is: {{ babyName }}</p>
    -->

</template>

<script>

// bear bones test 
export default {
  data() {
    return {
      message: "Hello World",
    };
  },
  methods: {
    printHello() {
      this.message = "hello, poop";
    },
  }
}
// import { HfInference } from "@huggingface/inference";
 
// const HF_ACCESS_TOKEN = process.env.HF_ACCESS_TOKEN;
// const inference = new HfInference(HF_ACCESS_TOKEN);
// console.log(inference);

// export default {
//   name: "App",
//   data() {
//     return {
//       message: "",
//       babyName: "",
//     };
//   },
//   methods: {
//     async getBabyName() {
//       const result = await inference.translation({
//         model: "gpt2",
//         inputs: `generate baby name for a ${this.message}`,
//         // 
//       });
//       this.babyName = result[0];
//     },
//   },
// };
// console.log("hello");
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
