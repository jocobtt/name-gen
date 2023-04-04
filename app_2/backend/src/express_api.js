const express = require('express');
const app = express();
const bodyParser = require('body-parser');
// import axios
const axios = require('axios');
// find a way to load my generate_names function


app.use(bodyParser.json());

const origins = [
    'http://localhost',
    'http://localhost:8000',
]

// https://vercel.com/guides/using-express-with-vercel

// enable cors 
app.use(function (req, res, next) {
    res.header("Access-Control-Allow-Origin", origins);
    res.header("Access-Control-Allow-Headers", "Origin, X-Requested-With, Content-Type, Accept");
    next();
});

app.get('/', function(req, res) {
    res.send("Welcome to the baby name generator API");
});

app.post()

app.post('/random_generator', function(req, res) {
    const { gender } = req.body;
    const name = generate_name(gender);
    res.json({ name });
});

app.listen(8000, function() {
    console.log('Baby name generator API listening on port 8000!');
});