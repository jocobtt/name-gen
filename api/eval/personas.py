"""Simulated parents for the taste-model benchmark.

Each persona is a hand-written list of names that share a recognisable taste. In a trial the
simulated parent "likes" a few of them and the model has to surface the rest from thousands of
candidates. These are synthetic, so results show whether the model can *recover a coherent taste*,
not how real parents behave. Names missing from the usable name universe are dropped at run time.
"""

# (sex, names)
PERSONAS: dict[str, tuple[str, list[str]]] = {
    "vintage girls": ("F", [
        "Eleanor", "Josephine", "Beatrice", "Florence", "Matilda", "Cecilia", "Rosalind", "Theodora",
        "Genevieve", "Adelaide", "Clementine", "Harriet", "Imogen", "Lucille", "Henrietta", "Philippa",
        "Winifred", "Evelyn", "Dorothea", "Millicent",
    ]),
    "short modern girls": ("F", [
        "Mia", "Ava", "Zoe", "Ivy", "Luna", "Nova", "Ella", "Lily", "Ada", "Eva", "Maya", "Aria",
        "Isla", "Lola", "Remi", "Skye", "Kai", "Nora", "Tessa", "Alma",
    ]),
    "nature girls": ("F", [
        "Willow", "Hazel", "Juniper", "Violet", "Daisy", "Poppy", "Iris", "Ember", "Aspen", "Sage",
        "Fern", "Marigold", "Meadow", "Wren", "Clover", "Ivy", "Rose", "Lily", "Olive", "Sky",
    ]),
    "irish girls": ("F", [
        "Aoife", "Saoirse", "Niamh", "Maeve", "Siobhan", "Fiona", "Brigid", "Eilish", "Cara", "Orla",
        "Roisin", "Sinead", "Keira", "Brenna", "Shannon", "Erin", "Kathleen", "Nora", "Maureen", "Deirdre",
    ]),
    "classic boys": ("M", [
        "James", "William", "Henry", "Thomas", "Charles", "Edward", "George", "Arthur", "Frederick",
        "Walter", "Albert", "Samuel", "Benjamin", "Oliver", "Theodore", "Alexander", "Nathaniel",
        "Jonathan", "Matthew", "Joseph",
    ]),
    "modern boys": ("M", [
        "Kai", "Jax", "Ezra", "Axel", "Atlas", "Bodhi", "Knox", "Zane", "Rowan", "Finn", "Beau",
        "Ryder", "Cruz", "Jett", "Asher", "Phoenix", "Kingston", "Maverick", "Easton", "Jaxon",
    ]),
    "short strong boys": ("M", [
        "Max", "Jack", "Sam", "Ben", "Luke", "Cole", "Jake", "Dean", "Owen", "Reid", "Cade", "Nash",
        "Tate", "Wade", "Troy", "Blake", "Grant", "Chase", "Seth", "Hugh",
    ]),
    "biblical girls": ("F", [
        "Ruth", "Esther", "Naomi", "Eden", "Hannah", "Leah", "Rachel", "Abigail", "Sarah", "Rebecca",
        "Miriam", "Eve", "Delilah", "Elizabeth", "Mary", "Anna", "Eliana", "Lydia", "Tabitha", "Judith",
    ]),
    "latina girls": ("F", [
        "Camila", "Valentina", "Sofia", "Isabella", "Mariana", "Gabriela", "Luciana", "Ximena", "Daniela",
        "Adriana", "Paloma", "Lucia", "Elena", "Marisol", "Catalina", "Renata", "Alma", "Rosa", "Carmen", "Fernanda",
    ]),
    "elegant girls": ("F", [
        "Victoria", "Alexandra", "Isabella", "Sophia", "Olivia", "Penelope", "Arabella", "Anastasia",
        "Catherine", "Josephine", "Gabriella", "Evangeline", "Cordelia", "Seraphina", "Valentina",
        "Charlotte", "Amelia", "Georgia", "Audrey", "Genevieve",
    ]),
    "trendy girls": ("F", [
        "Harper", "Aubrey", "Aaliyah", "Kinsley", "Paisley", "Brooklyn", "Everly", "Riley", "Kennedy",
        "Ariana", "Zuri", "Londyn", "Nevaeh", "Reagan", "Emery", "Hadley", "Sloane", "Piper", "Journee", "Melody",
    ]),
    "biblical boys": ("M", [
        "Noah", "Elijah", "Isaac", "Jacob", "Caleb", "Joshua", "Daniel", "David", "Gabriel", "Levi",
        "Micah", "Ezekiel", "Jonah", "Adam", "Asher", "Eli", "Aaron", "Moses", "Josiah", "Nathan",
    ]),
    "vintage boys": ("M", [
        "Theodore", "Arthur", "Walter", "Edwin", "Franklin", "Leonard", "Harold", "Clarence", "Oscar",
        "Hugo", "Felix", "Otis", "Silas", "August", "Wesley", "Vincent", "Louis", "Calvin", "Everett", "Ellis",
    ]),
    "latino boys": ("M", [
        "Mateo", "Santiago", "Sebastian", "Diego", "Alejandro", "Javier", "Carlos", "Luis", "Miguel",
        "Angel", "Adrian", "Emilio", "Leonardo", "Rafael", "Julian", "Xavier", "Fernando", "Jorge", "Marco", "Andres",
    ]),
    "diminutive boys": ("M", [
        "Charlie", "Archie", "Freddie", "Teddy", "Bobby", "Johnny", "Billy", "Jimmy", "Tommy", "Danny",
        "Willie", "Eddie", "Joey", "Ricky", "Benny", "Louie", "Jackie", "Vinny", "Sonny", "Jerry",
    ]),
    "outdoorsy boys": ("M", [
        "River", "Rowan", "Jasper", "Hunter", "Sawyer", "Reed", "Brooks", "Forrest", "Heath", "Flynn",
        "Wolf", "Ash", "Atlas", "Bryce", "Dallas", "Colt", "Ridge", "Cliff", "Boone", "Gage",
    ]),
}

# Tune on "dev"; report on "test", which no tuning ever looks at.
SPLIT: dict[str, str] = {
    "vintage girls": "dev", "short modern girls": "dev", "nature girls": "dev", "classic boys": "dev",
    "modern boys": "dev", "biblical girls": "dev", "latina girls": "dev", "vintage boys": "dev",
    "irish girls": "test", "short strong boys": "test", "elegant girls": "test", "trendy girls": "test",
    "biblical boys": "test", "latino boys": "test", "diminutive boys": "test", "outdoorsy boys": "test",
}
