<template>
  <v-app full-height full-width>
    <div class="container">
    <NavBar />
  </div>
  <v-main>
    <v-container>
      <router-view></router-view>
    </v-container>
  </v-main>
  <div>
    <Footer />
  </div>
  </v-app>
</template>

<script>
//import { defineComponent } from 'vue';
import { useRouter } from 'vue-router';
import NavBar from "./components/NavBar.vue";
import Footer from "./components/AppFooter.vue";
export default {
  name: "App",
  components: {
    NavBar,
    Footer,
  },
};
</script>

<style>
.buttons {
  margin-top: 2rem;
}
</style>
