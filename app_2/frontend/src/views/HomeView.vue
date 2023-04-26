<template>
  <div id="home-page">
    <h1>👶🏻 Baby Name Generator</h1>
    <div id="main-part">
      <p> This App showcases a few different ways to generate potential names for a baby. Try it out in the different pages we have available and please give any feedback you have, if any!</p>
      <br />
      <p> The first model is a randomly generated name using a Large Language Model! If you want to learn more go to the about page.</p>
      <!-- change this to instead be a directory of sorts and intro -->
    </div>
  </div>
</template>

<script>
export default {
  name: "HomeView",
};
</script>

<style>
html,
body {
  height: 100%;
  margin: 0;
}

body {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

#app {
  width: 80%;
  max-width: 720px;
  font-family: Avenir, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-align: center;
  color: #2c3e50;
  padding: 2rem;
  background-color: #f8f9fa;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

.input-container {
  display: flex;
  justify-content: center;
  margin-bottom: 1.5rem;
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

/* Media query for extra small devices (phones) */
@media (max-width: 575.98px) {
  #app {
    width: 100%;
  }
}

/* Media query for small devices (tablets) */
@media (min-width: 576px) and (max-width: 767.98px) {
  #app {
    width: 90%;
  }
}
</style>