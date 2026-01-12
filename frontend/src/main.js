import { createApp } from 'vue';
import './style.css'; 
import App from './App.vue';
import router from './router';
// to use fastapi 
import axios from 'axios';
  axios.defaults.withCredentials = true;
  axios.defaults.baseURL = 'http://localhost:8000/'; // our FastAPI server in cloud run. If we host the fastapi server elsewhere we can just change the url parameter here

// add vuetify 
import "vuetify/styles";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

const vuetify = createVuetify({
    components,
    directives,
});

createApp(App).use(router).use(vuetify).mount('#app');

