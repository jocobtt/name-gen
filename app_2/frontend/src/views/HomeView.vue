<template>
  <v-container id="home-page">
    <v-row justify="center">
      <v-col cols="12" sm="8" md="6">
        <h1>👶🏻 Baby Name Generator</h1>
        <div id="main-part">
          <p>
            This App showcases a few different ways to generate potential names
            for a baby. Try it out in the different pages we have available and
            please give any feedback you have, if any!
          </p>
          <br />
          <p>
            The first model is a randomly generated name using a Large Language
            Model! If you want to learn more go to the about page.
          </p>
          <!-- change this to instead be a directory of sorts and intro -->
        </div>
      </v-col>
    </v-row>
  </v-container>
</template>

<script>
export default {
  name: "HomeView",
};
</script>

<style>
#home-page {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}
</style>