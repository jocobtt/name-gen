import { createApp } from 'vue';
import './style.css'; 
import App from './App.vue';
import router from './router';

// add vuetify 
import "vuetify/styles";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

const vuetify = createVuetify({
    components,
    directives,
});

//axios.defaults.withCredentials = true;
//axios.defaults.baseURL = 'http://localhost:5000/'; // our FastAPI server

createApp(App).use(router).use(vuetify).mount('#app');

