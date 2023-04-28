<template>
  <div class="container">
    <NavBar />
  </div>
  <routerView></routerView>
  <!-- <div id="app">
    <h1>👶 Baby Name Generator</h1>
    <div id="main-part">
      <p> This App showcases a few different ways to generate potential names for a baby. Try it out in the different pages we have available and please give any feedback you have, if any!</p>
       change this to instead be a directory of sorts and intro
    </div>
  </div> -->
  <div>
    <Footer />
  </div>
</template>

<script>
//import { defineComponent } from 'vue';
import { useRouter } from 'vue-router';
import NavBar from "./components/NavBar.vue";
import Footer from "./components/AppFooter.vue";
const router = useRouter();
export default {
  name: "App",
  components: {
    NavBar,
    Footer,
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
  max-width: 100%; /* Update max-width */
  min-height: 100vh; /* Add min-height */
  margin: 0 auto; /* Update margin */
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
