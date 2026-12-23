import csv, matplotlib.pyplot as plt

with open("pixels.csv") as f:
    pts = [[float(v) for v in row] for row in list(csv.reader(f))[1:]]
ax = plt.figure().add_subplot(projection="3d")
ax.scatter(*zip(*pts))
plt.show()
