<template>
  <header>
    <nav class="navbar navbar-dark bg-dark">
      <div class="container">
        <a class="navbar-brand" href="/">Baby Name Generator</a>
        <div class="collapse navbar-collapse" id="navbarCollapse">
          <ul class="navbar-nav me-auto mb-2 mb-md-0">
            <li class="nav-item">
              <router-link class="nav-link" to="/home">Home</router-link>
            </li>
            <li class="nav-item">
              <router-link class="nav-link" to="/about">About</router-link>
            </li>
            <!-- <li class="nav-item">
              <router-link class="nav-link" to="/llm">Generate A Name</router-link>
            </li> -->
            <li class="nav-item">
              <router-link class="nav-link" to="/random_gen">Random Name</router-link>
            </li>
              <li class="nav-item">
              <router-link class="nav-link" to="/contact">Contact</router-link>
            </li>
          </ul>
        </div>
      </div>
    </nav>
  </header>
</template>

<script>
import { defineComponent } from 'vue';
import { useRouter } from 'vue-router';
const router = useRouter();
export default defineComponent({
  name: 'NavBar',
});
</script>

<style scoped>
a {
  cursor: pointer;
}
</style>

<style>
.navbar {
  display: center;
  justify-content: space-between;
  align-items: center;
  background-color: rgb(122, 191, 247);
  padding: 10px;
}

.navbar-brand {
  font-size: 24px;
  font-weight: bold;
  /* center the text */
  display: center;
  text-decoration: none;
  color: #333;
}

.navbar-nav {
  display: flex;
  list-style: none;
  margin: 0;
  padding: 0;
}

.nav-item {
  margin-left: 10px;
}

.nav-link {
  font-size: 18px;
  text-decoration: none;
  color: #333;
}

.nav-link:hover {
  text-decoration: underline;
}
</style>