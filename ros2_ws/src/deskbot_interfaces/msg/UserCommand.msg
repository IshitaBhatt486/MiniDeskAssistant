# A person gave a command (typed, clicked, spoken, /cmd_vel). Trips, dances and AI plans end when they see one.
std_msgs/Header header       # when: one older than the running trip's own command does not end it
string node                 # the node that received it
string text
