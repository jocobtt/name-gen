"""max_length = max([len(name) for name in names]) # find the maximum length of names
chars = set(''.join(names)) # find all unique characters used in names
char_indices = dict((c, i) for i, c in enumerate(chars)) # map characters to indices
indices_char = dict((i, c) for i, c in enumerate(chars)) # map indices to characters

# convert names to numerical representations
x = np.zeros((len(names), max_length, len(chars)), dtype=np.bool)
y = np.zeros((len(names), max_length, len(chars)), dtype=np.bool)
for i, name in enumerate(names):
    for t, char in enumerate(name):
        x[i, t, char_indices[char]] = 1
        if t < len(name) - 1:
            y[i, t, char_indices[name[t + 1]]] = 1

# build the model
model = tf.keras.Sequential()
model.add(tf.keras.layers.LSTM(128, input_shape=(max_length, len(chars))))
model.add(tf.keras.layers.Dense(len(chars), activation='softmax'))
model.compile(loss='categorical_crossentropy', optimizer='adam')

# train the model
model.fit(x, y, epochs=100)

# save the model in TensorFlow Lite format
converter = tf.lite.TFLiteConverter.from_keras_model(model)
tflite_model = converter.convert()
open("model.tflite", "wb").write(tflite_model)
"""
